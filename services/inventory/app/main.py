from fastapi import FastAPI
from app.warehouses import router as warehouses_router
from app.stock import router as stock_router

from app.products import router as products_router

app = FastAPI(title="Tally Inventory Service")

app.include_router(products_router)
app.include_router(warehouses_router)
app.include_router(stock_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "inventory"}
