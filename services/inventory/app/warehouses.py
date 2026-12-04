from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Warehouse
from tally_common.db import get_session
from tally_common.paging import Page, page
from tally_common.security import CurrentUser, get_current_user, require_roles

router = APIRouter(prefix="/warehouses", tags=["warehouses"])


class WarehouseCreate(BaseModel):
    warehouse_name: str = Field(min_length=1, max_length=50)
    location_code: str = Field(min_length=1, max_length=50)


class WarehouseUpdate(BaseModel):
    """Every field is optional, but none can be null."""

    warehouse_name: str = Field(default=None, min_length=1, max_length=50)
    location_code: str = Field(default=None, min_length=1, max_length=50)


class WarehouseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    warehouse_id: int
    warehouse_name: str
    location_code: str


def find_warehouse(session: Session, warehouse_id: int) -> Warehouse:
    warehouse = session.get(Warehouse, warehouse_id)
    if warehouse is None:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    return warehouse


@router.get("", response_model=list[WarehouseResponse])
def list_warehouses(
    paging: Page = Depends(page),
    _user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    return session.scalars(
        select(Warehouse).order_by(Warehouse.warehouse_id).limit(paging.limit).offset(paging.offset)
    ).all()


@router.get("/{warehouse_id}", response_model=WarehouseResponse)
def get_warehouse(
    warehouse_id: int,
    _user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    return find_warehouse(session, warehouse_id)


# A duplicate location_code is rejected by the database and reported as 409.
@router.post("", status_code=201, response_model=WarehouseResponse)
def create_warehouse(
    data: WarehouseCreate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    warehouse = Warehouse(**data.model_dump())
    session.add(warehouse)
    session.commit()
    return warehouse


@router.patch("/{warehouse_id}", response_model=WarehouseResponse)
def update_warehouse(
    warehouse_id: int,
    data: WarehouseUpdate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    warehouse = find_warehouse(session, warehouse_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(warehouse, field, value)
    session.commit()
    return warehouse


@router.delete("/{warehouse_id}", status_code=204)
def delete_warehouse(
    warehouse_id: int,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    """Delete an unused warehouse. One that has ever held stock returns 409."""
    session.delete(find_warehouse(session, warehouse_id))
    session.commit()
