from fastapi import FastAPI

from app.products import router as products_router
from app.stock import router as stock_router
from app.warehouses import router as warehouses_router
from tally_common.app import build_app


def create_app() -> FastAPI:
    return build_app("inventory", [products_router, warehouses_router, stock_router])


app = create_app()
