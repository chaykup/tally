
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Warehouse
from tally_common.db import get_session
from tally_common.security import CurrentUser, get_current_user, require_roles

router = APIRouter(prefix="/warehouses", tags=["warehouses"])


class WarehouseCreate(BaseModel):
    warehouse_name: str = Field(min_length=1, max_length=50)
    location_code: str = Field(min_length=1, max_length=50)


class WarehouseUpdate(BaseModel):
    warehouse_name: str | None = Field(default=None, min_length=1, max_length=50)
    location_code: str | None = Field(default=None, min_length=1, max_length=50)


@router.get("")
def list_warehouses(
    _user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    warehouses = session.scalars(
        select(Warehouse).order_by(Warehouse.warehouse_id)
    )

    result = []

    for w in warehouses:
        result.append({
            "warehouse_id": w.warehouse_id,
            "warehouse_name": w.warehouse_name,
            "location_code": w.location_code,
        })

    return result


@router.post("", status_code=201)
def create_warehouse(
    data: WarehouseCreate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    warehouse = Warehouse(
        warehouse_name=data.warehouse_name,
        location_code=data.location_code,
    )

    session.add(warehouse)
    session.commit()
    session.refresh(warehouse)

    return {
        "warehouse_id": warehouse.warehouse_id,
        "warehouse_name": warehouse.warehouse_name,
        "location_code": warehouse.location_code,
    }


@router.patch("/{warehouse_id}")
def update_warehouse(
    warehouse_id: int,
    data: WarehouseUpdate,
    _user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
):
    warehouse = session.get(Warehouse, warehouse_id)

    if not warehouse:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    updates = data.model_dump(exclude_unset=True)

    for field, value in updates.items():
        if value is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")
        setattr(warehouse, field, value)

    session.commit()
    session.refresh(warehouse)

    return {
        "warehouse_id": warehouse.warehouse_id,
        "warehouse_name": warehouse.warehouse_name,
        "location_code": warehouse.location_code,
    }
