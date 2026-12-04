from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import owned_by
from app.models import Customer, users
from tally_common.db import get_session
from tally_common.paging import Page, page
from tally_common.security import CurrentUser, get_current_user, require_roles

router = APIRouter(prefix="/customers", tags=["customers"])

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class CustomerCreate(BaseModel):
    customer_name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=255, pattern=EMAIL)
    phone: str | None = Field(default=None, max_length=32)
    user_id: int | None = Field(default=None, description="The customer's own login, if they have one.")
    sales_rep_id: int | None = Field(
        default=None, description="Required for admins. Sales reps always get the account themselves."
    )


class CustomerUpdate(BaseModel):
    """Every field is optional. Only phone and user_id can be set to null."""

    customer_name: str = Field(default=None, min_length=1, max_length=100)
    email: str = Field(default=None, max_length=255, pattern=EMAIL)
    phone: str | None = Field(default=None, max_length=32)
    user_id: int | None = None
    sales_rep_id: int = Field(default=None, description="Admins only.")


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    customer_id: int
    customer_name: str
    email: str
    phone: str | None
    user_id: int | None
    sales_rep_id: int


def find_customer(session: Session, customer_id: int, user: CurrentUser) -> Customer:
    customer = session.scalar(select(Customer).where(Customer.customer_id == customer_id, owned_by(user)))
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


def check_role(session: Session, field: str, user_id: int | None, role: str) -> None:
    """A login can only be linked in a way that matches its role."""
    if user_id is None:
        return
    if session.scalar(select(users.c.role).where(users.c.user_id == user_id)) != role:
        raise HTTPException(status_code=422, detail=f"{field} must be an existing user with the {role} role")


@router.get("", response_model=list[CustomerResponse])
def list_customers(
    paging: Page = Depends(page),
    user: CurrentUser = Depends(require_roles("admin", "sales")),
    session: Session = Depends(get_session),
):
    return session.scalars(
        select(Customer)
        .where(owned_by(user))
        .order_by(Customer.customer_id)
        .limit(paging.limit)
        .offset(paging.offset)
    ).all()


@router.get("/me", response_model=CustomerResponse)
def get_my_customer(
    user: CurrentUser = Depends(require_roles("customer")),
    session: Session = Depends(get_session),
):
    """The signed-in customer's own profile, including the customer_id needed to place orders."""
    customer = session.scalar(select(Customer).where(owned_by(user)))
    if customer is None:
        raise HTTPException(status_code=404, detail="No customer profile is linked to this login yet")
    return customer


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: int,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    return find_customer(session, customer_id, user)


# A duplicate email or login is rejected by the database and reported as 409.
@router.post("", status_code=201, response_model=CustomerResponse)
def create_customer(
    data: CustomerCreate,
    user: CurrentUser = Depends(require_roles("admin", "sales")),
    session: Session = Depends(get_session),
):
    values = data.model_dump()
    if user.role == "sales":
        values["sales_rep_id"] = user.user_id
    elif data.sales_rep_id is None:
        raise HTTPException(status_code=422, detail="sales_rep_id is required")
    else:
        check_role(session, "sales_rep_id", data.sales_rep_id, "sales")
    check_role(session, "user_id", data.user_id, "customer")

    customer = Customer(**values)
    session.add(customer)
    session.commit()
    return customer


@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: int,
    data: CustomerUpdate,
    user: CurrentUser = Depends(require_roles("admin", "sales")),
    session: Session = Depends(get_session),
):
    customer = find_customer(session, customer_id, user)
    updates = data.model_dump(exclude_unset=True)
    if "sales_rep_id" in updates:
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Only admins can reassign a customer")
        check_role(session, "sales_rep_id", updates["sales_rep_id"], "sales")
    check_role(session, "user_id", updates.get("user_id"), "customer")

    for field, value in updates.items():
        setattr(customer, field, value)
    session.commit()
    return customer


@router.delete("/{customer_id}", status_code=204)
def delete_customer(
    customer_id: int,
    user: CurrentUser = Depends(require_roles("admin", "sales")),
    session: Session = Depends(get_session),
):
    """Delete a customer with no orders. One with order history returns 409."""
    session.delete(find_customer(session, customer_id, user))
    session.commit()
