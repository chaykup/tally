from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product
from tally_common.db import get_session
from tally_common.paging import Page, page
from tally_common.security import CurrentUser, get_current_user, require_roles

router = APIRouter(prefix="/products", tags=["products"])


class ProductCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=100)
    sku: str = Field(min_length=1, max_length=32)
    unit_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    description: str | None = Field(default=None, max_length=500)


class ProductUpdate(BaseModel):
    """Every field is optional. Only description can be set to null."""

    item_name: str = Field(default=None, min_length=1, max_length=100)
    sku: str = Field(default=None, min_length=1, max_length=32)
    unit_price: Decimal = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool = None


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: int
    item_name: str
    sku: str
    unit_price: Decimal
    description: str | None
    is_active: bool


def find_product(session: Session, item_id: int) -> Product:
    product = session.get(Product, item_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def check_sku_is_free(session: Session, sku: str, item_id: int | None = None) -> None:
    owner = session.scalar(select(Product.item_id).where(Product.sku == sku))
    if owner is not None and owner != item_id:
        raise HTTPException(status_code=409, detail="SKU already exists")


@router.get("", response_model=list[ProductResponse])
def list_products(
    paging: Page = Depends(page),
    _user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Active products. Discontinued ones can still be read by ID."""
    return session.scalars(
        select(Product)
        .where(Product.is_active)
        .order_by(Product.item_id)
        .limit(paging.limit)
        .offset(paging.offset)
    ).all()


@router.get("/{item_id}", response_model=ProductResponse)
def get_product(
    item_id: int,
    _user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    return find_product(session, item_id)


@router.post("", status_code=201, response_model=ProductResponse)
def create_product(
    data: ProductCreate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    check_sku_is_free(session, data.sku)
    product = Product(**data.model_dump())
    session.add(product)
    session.commit()
    return product


@router.patch("/{item_id}", response_model=ProductResponse)
def update_product(
    item_id: int,
    data: ProductUpdate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    product = find_product(session, item_id)
    updates = data.model_dump(exclude_unset=True)
    if "sku" in updates:
        check_sku_is_free(session, updates["sku"], item_id)
    for field, value in updates.items():
        setattr(product, field, value)
    session.commit()
    return product


@router.delete("/{item_id}", status_code=204)
def delete_product(
    item_id: int,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    """Discontinue a product. The row stays because past orders refer to it."""
    find_product(session, item_id).is_active = False
    session.commit()
