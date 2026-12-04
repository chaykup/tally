from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deps import owned_by
from app.models import Customer, Invoice, InvoiceStatus, Order, OrderLine, OrderStatus
from app.orders import scoped_orders
from tally_common.audit import set_change_context
from tally_common.db import get_session
from tally_common.paging import Page, page
from tally_common.security import CurrentUser, get_current_user, require_roles

router = APIRouter(prefix="/invoices", tags=["invoices"])

PAYMENT_TERM = timedelta(days=30)


class InvoiceCreate(BaseModel):
    order_id: int
    due_date: date | None = None  # defaults to 30 days from today


class InvoiceUpdate(BaseModel):
    status: Literal["paid", "void"]


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    invoice_id: int
    order_id: int
    invoice_number: str
    issue_date: datetime
    due_date: date
    amount: Decimal
    status: InvoiceStatus
    paid_at: datetime | None


def scoped_invoices(user: CurrentUser):
    return (
        select(Invoice)
        .join(Order, Order.order_id == Invoice.order_id)
        .join(Customer, Customer.customer_id == Order.customer_id)
        .where(owned_by(user))
    )


@router.get("", response_model=list[InvoiceResponse])
def list_invoices(
    status: InvoiceStatus | None = None,
    paging: Page = Depends(page),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    query = scoped_invoices(user)
    if status is not None:
        query = query.where(Invoice.status == status)
    return session.scalars(
        query.order_by(Invoice.invoice_id.desc()).limit(paging.limit).offset(paging.offset)
    ).all()


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(
    invoice_id: int,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    invoice = session.scalar(scoped_invoices(user).where(Invoice.invoice_id == invoice_id))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


@router.post("", status_code=201, response_model=InvoiceResponse)
def create_invoice(
    data: InvoiceCreate,
    user: CurrentUser = Depends(require_roles("admin", "sales")),
    session: Session = Depends(get_session),
):
    """Invoice a confirmed order. The order becomes 'invoiced' in the same transaction."""
    today = datetime.now(timezone.utc).date()
    if data.due_date is not None and data.due_date < today:
        raise HTTPException(status_code=422, detail="due_date cannot be in the past")

    order = session.scalar(
        scoped_orders(user).where(Order.order_id == data.order_id).with_for_update(of=Order)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != OrderStatus.confirmed:
        raise HTTPException(status_code=409, detail="Only confirmed orders can be invoiced")

    amount = session.scalar(
        select(func.sum(OrderLine.quantity * OrderLine.unit_price)).where(OrderLine.order_id == order.order_id)
    )
    set_change_context(session, user_id=user.user_id)
    order.status = OrderStatus.invoiced
    invoice = Invoice(
        order_id=order.order_id,
        invoice_number=f"INV-{order.order_id:05d}",
        due_date=data.due_date or today + PAYMENT_TERM,
        amount=amount or Decimal("0.00"),
    )
    session.add(invoice)
    session.commit()
    return invoice


@router.patch("/{invoice_id}", response_model=InvoiceResponse)
def update_invoice(
    invoice_id: int,
    data: InvoiceUpdate,
    user: CurrentUser = Depends(require_roles("admin", "sales")),
    session: Session = Depends(get_session),
):
    """Mark an unpaid invoice as paid or void. Either one is final."""
    invoice = session.scalar(
        scoped_invoices(user).where(Invoice.invoice_id == invoice_id).with_for_update(of=Invoice)
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.status != InvoiceStatus.unpaid:
        raise HTTPException(status_code=409, detail=f"Invoice is already {invoice.status.value}")

    invoice.status = InvoiceStatus(data.status)
    if invoice.status == InvoiceStatus.paid:
        invoice.paid_at = datetime.now(timezone.utc)
    session.commit()
    return invoice
