from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product
from tally_common.db import get_session
from tally_common.security import CurrentUser, get_current_user

from decimal import Decimal
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from tally_common.security import require_roles

router = APIRouter(prefix="/products", tags=["products"])


# Example endpoint showing the pattern: auth dependency, session dependency, ORM query.
@router.get("")
def list_products(
    _user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    products = session.scalars(select(Product).where(Product.is_active).order_by(Product.item_id))
    return [
        {"item_id": p.item_id, "sku": p.sku, "item_name": p.item_name, "unit_price": str(p.unit_price)}
        for p in products
    ]


# TODO(inventory): create/update products, warehouses, stock receipts and adjustments.

class ProductCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=100)
    sku: str = Field(min_length=1, max_length=32)
    unit_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    description: str | None = Field(default=None, max_length=500)
    
class ProductUpdate(BaseModel):
     item_name: str | None = Field(default=None, min_length=1, max_length=100)
     sku: str | None = Field(default=None, min_length=1, max_length=32)
     unit_price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
     description: str | None = Field(default=None, max_length=500)   


@router.post("", status_code=201)
def create_product(
    data: ProductCreate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    existing = session.scalar(
        select(Product).where(Product.sku == data.sku)
    )

    if existing:
        raise HTTPException(status_code=409, detail="SKU already exists")

    product = Product(
        item_name=data.item_name,
        sku=data.sku,
        unit_price=data.unit_price,
        description=data.description,
    )

    session.add(product)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Product already exists")

    session.refresh(product)

    return {
        "item_id": product.item_id,
        "item_name": product.item_name,
        "sku": product.sku,
        "unit_price": str(product.unit_price),
    }

    


@router.patch("/{item_id}")
def update_product(
    item_id: int,
    data: ProductUpdate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    product = session.get(Product, item_id)

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if data.sku is not None:
        existing = session.scalar(
            select(Product).where(
                Product.sku == data.sku,
                Product.item_id != item_id
            )
        )

        if existing:
            raise HTTPException(status_code=409, detail="SKU already exists")

    updates = data.model_dump(exclude_unset=True)

    for field, value in updates.items():
        setattr(product, field, value)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Update conflicts with database constraints")

    session.refresh(product)

    return {
        "item_id": product.item_id,
        "item_name": product.item_name,
        "sku": product.sku,
        "unit_price": str(product.unit_price),
        "description": product.description,
    }
