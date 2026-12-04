from fastapi import FastAPI

from app.customers import router as customers_router
from app.invoices import router as invoices_router
from app.orders import router as orders_router
from tally_common.app import build_app


def create_app() -> FastAPI:
    return build_app("transactions", [customers_router, orders_router, invoices_router])


app = create_app()
