from fastapi import FastAPI

from app.inventory_reports import router as inventory_router
from app.order_reports import router as order_router
from app.sales_reports import router as sales_router
from tally_common.app import build_app


def create_app() -> FastAPI:
    return build_app(
        "analytics",
        [sales_router, order_router, inventory_router],
        description="Read-only reports over the analytics views. Admin and sales users only.",
    )


app = create_app()
