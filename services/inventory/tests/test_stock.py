from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tally_common.testing import auth_header, requires_db

client = TestClient(app)
ADMIN = auth_header("admin")
API = "/api/v1"


def post(path, **body):
    return client.post(f"{API}{path}", headers=ADMIN, json=body)


def quantities(item_id):
    rows = client.get(f"{API}/stock/{item_id}", headers=ADMIN).json()
    return {row["warehouse_id"]: row["quantity"] for row in rows}


@pytest.fixture
def item_id():
    """A new product, stocked at warehouse 1 (10 units) and warehouse 2 (none)."""
    sku = f"STK-{uuid4().hex[:8]}"
    item = post("/products", item_name="Stocked", sku=sku, unit_price="5.00").json()["item_id"]
    assert post("/stock", item_id=item, warehouse_id=1, quantity=10).status_code == 201
    assert post("/stock", item_id=item, warehouse_id=2).status_code == 201
    return item


@requires_db
def test_new_product_can_be_stocked_received_and_adjusted(item_id):
    assert quantities(item_id) == {1: 10, 2: 0}
    assert post("/stock/receive", item_id=item_id, warehouse_id=2, quantity=4).json()["quantity"] == 4

    adjusted = client.patch(
        f"{API}/stock/adjust",
        headers=ADMIN,
        json={"item_id": item_id, "warehouse_id": 1, "quantity": 8, "reorder_threshold": 3},
    )
    assert (adjusted.json()["quantity"], adjusted.json()["reorder_threshold"]) == (8, 3)
    assert quantities(item_id) == {1: 8, 2: 4}


@requires_db
def test_transfer_moves_stock_or_changes_nothing(item_id):
    move = {"item_id": item_id, "from_warehouse_id": 1, "to_warehouse_id": 2}
    assert post("/stock/transfer", **move, quantity=6).status_code == 200
    assert quantities(item_id) == {1: 4, 2: 6}

    assert post("/stock/transfer", **move, quantity=5).status_code == 409
    assert quantities(item_id) == {1: 4, 2: 6}


@requires_db
def test_stock_conflicts_and_missing_records(item_id):
    assert post("/stock", item_id=item_id, warehouse_id=1).status_code == 409
    assert post("/stock", item_id=9999, warehouse_id=1).status_code == 404
    assert post("/stock", item_id=item_id, warehouse_id=9999).status_code == 404
    assert client.get(f"{API}/stock/9999", headers=ADMIN).status_code == 404


@requires_db
def test_quantity_too_large_for_the_database_is_422(item_id):
    assert post("/stock/receive", item_id=item_id, warehouse_id=1, quantity=2**40).status_code == 422


def test_invalid_quantity_is_422():
    assert post("/stock/receive", item_id=1, warehouse_id=1, quantity=0).status_code == 422


@requires_db
def test_warehouse_lifecycle():
    created = post("/warehouses", warehouse_name="Reno", location_code="RN-01")
    assert created.status_code == 201
    url = f"{API}/warehouses/{created.json()['warehouse_id']}"

    assert client.patch(url, headers=ADMIN, json={"warehouse_name": "Reno 2"}).json()["warehouse_name"] == "Reno 2"
    assert client.get(url, headers=ADMIN).json()["warehouse_name"] == "Reno 2"
    assert client.delete(url, headers=ADMIN).status_code == 204
    assert client.get(url, headers=ADMIN).status_code == 404


@requires_db
def test_warehouse_conflicts_are_409():
    assert post("/warehouses", warehouse_name="Copy", location_code="LA-01").status_code == 409
    assert client.delete(f"{API}/warehouses/1", headers=ADMIN).status_code == 409  # holds stock
