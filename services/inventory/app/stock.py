from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product, Stock, Warehouse
from tally_common.audit import set_change_context
from tally_common.db import get_session
from tally_common.security import CurrentUser, get_current_user, require_roles

router = APIRouter(prefix="/stock", tags=["stock"])


class StockCreate(BaseModel):
    item_id: int
    warehouse_id: int
    quantity: int = Field(default=0, ge=0)
    reorder_threshold: int = Field(default=0, ge=0)


class StockChange(BaseModel):
    item_id: int
    warehouse_id: int
    quantity: int = Field(gt=0)


class StockAdjustment(BaseModel):
    item_id: int
    warehouse_id: int
    quantity: int = Field(ge=0)
    reorder_threshold: int = Field(default=None, ge=0)


class StockTransfer(BaseModel):
    item_id: int
    from_warehouse_id: int
    to_warehouse_id: int
    quantity: int = Field(gt=0)


def find_stock(session, item_id, warehouse_id):
    return session.scalar(
        select(Stock).where(
            Stock.item_id == item_id,
            Stock.warehouse_id == warehouse_id
        ).with_for_update()
    )


def stock_result(stock):
    return {
        "inventory_id": stock.inventory_id,
        "item_id": stock.item_id,
        "warehouse_id": stock.warehouse_id,
        "quantity": stock.quantity,
        "reorder_threshold": stock.reorder_threshold,
    }


@router.get("/{item_id}")
def view_stock(
    item_id: int,
    _user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if not session.get(Product, item_id):
        raise HTTPException(status_code=404, detail="Product not found")

    stocks = session.scalars(
        select(Stock)
        .where(Stock.item_id == item_id)
        .order_by(Stock.warehouse_id)
    )

    result = []

    for stock in stocks:
        result.append(stock_result(stock))

    return result


@router.post("", status_code=201)
def create_stock(
    data: StockCreate,
    user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    """Start stocking a product at a warehouse. It can be received and sold from then on."""
    if not session.get(Product, data.item_id):
        raise HTTPException(status_code=404, detail="Product not found")

    if not session.get(Warehouse, data.warehouse_id):
        raise HTTPException(status_code=404, detail="Warehouse not found")

    if find_stock(session, data.item_id, data.warehouse_id):
        raise HTTPException(status_code=409, detail="Product is already stocked at this warehouse")

    set_change_context(session, movement_reason="initial", user_id=user.user_id)
    stock = Stock(**data.model_dump())
    session.add(stock)
    session.commit()

    return stock_result(stock)


@router.post("/receive")
def receive_stock(
    data: StockChange,
    user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    if not session.get(Product, data.item_id):
        raise HTTPException(status_code=404, detail="Product not found")

    if not session.get(Warehouse, data.warehouse_id):
        raise HTTPException(status_code=404, detail="Warehouse not found")

    stock = find_stock(session, data.item_id, data.warehouse_id)

    if not stock:
        raise HTTPException(status_code=404, detail="Stock record not found")

    set_change_context(
        session,
        movement_reason="receipt",
        order_id=None,
        user_id=user.user_id,
    )

    stock.quantity += data.quantity

    session.commit()
    session.refresh(stock)

    return stock_result(stock)


@router.patch("/adjust")
def adjust_stock(
    data: StockAdjustment,
    user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    stock = find_stock(session, data.item_id, data.warehouse_id)

    if not stock:
        raise HTTPException(status_code=404, detail="Stock record not found")

    set_change_context(
        session,
        movement_reason="adjustment",
        order_id=None,
        user_id=user.user_id,
    )

    stock.quantity = data.quantity
    if data.reorder_threshold is not None:
        stock.reorder_threshold = data.reorder_threshold

    session.commit()
    session.refresh(stock)

    return stock_result(stock)


@router.post("/transfer")
def transfer_stock(
    data: StockTransfer,
    user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    if data.from_warehouse_id == data.to_warehouse_id:
        raise HTTPException(
            status_code=422,
            detail="Warehouses must be different"
        )

    warehouse_ids = sorted([
        data.from_warehouse_id,
        data.to_warehouse_id,
    ])

    stocks = session.scalars(
        select(Stock)
        .where(
            Stock.item_id == data.item_id,
            Stock.warehouse_id.in_(warehouse_ids)
        )
        .order_by(Stock.warehouse_id)
        .with_for_update()
    ).all()

    source = None
    destination = None

    for stock in stocks:
        if stock.warehouse_id == data.from_warehouse_id:
            source = stock

        if stock.warehouse_id == data.to_warehouse_id:
            destination = stock

    if not source or not destination:
        raise HTTPException(
            status_code=404,
            detail="Stock record not found in one or both warehouses"
        )

    if source.quantity < data.quantity:
        raise HTTPException(
            status_code=409,
            detail="Insufficient stock"
        )

    set_change_context(
        session,
        movement_reason="transfer",
        order_id=None,
        user_id=user.user_id,
    )

    source.quantity -= data.quantity
    destination.quantity += data.quantity

    session.commit()

    return {
        "item_id": data.item_id,
        "from_warehouse_id": data.from_warehouse_id,
        "to_warehouse_id": data.to_warehouse_id,
        "quantity_transferred": data.quantity,
    }
