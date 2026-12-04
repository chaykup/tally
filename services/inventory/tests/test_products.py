import pytest
from fastapi.testclient import TestClient

from app.main import app
from tally_common.testing import auth_header, requires_db

client = TestClient(app)
PRODUCTS = "/api/v1/products"
ADMIN = auth_header("admin")


def test_health():
    assert client.get("/health").json() == {"status": "ok", "service": "inventory"}


@requires_db
def test_list_products_returns_active_seed_products():
    response = client.get(PRODUCTS, headers=auth_header("sales"))
    assert response.status_code == 200
    skus = [p["sku"] for p in response.json()]
    assert "WID-001" in skus
    assert "OLD-001" not in skus  # inactive


@requires_db
def test_list_products_is_paginated():
    everything = client.get(PRODUCTS, headers=ADMIN).json()
    assert client.get(f"{PRODUCTS}?limit=1&offset=1", headers=ADMIN).json() == everything[1:2]


@requires_db
def test_product_lifecycle():
    created = client.post(
        PRODUCTS, headers=ADMIN, json={"item_name": "Lamp", "sku": "LMP-1", "unit_price": "12.50"}
    )
    assert created.status_code == 201
    url = f"{PRODUCTS}/{created.json()['item_id']}"
    assert client.get(url, headers=ADMIN).json() == created.json()

    updated = client.patch(url, headers=ADMIN, json={"unit_price": "15.00"})
    assert updated.status_code == 200
    assert (updated.json()["unit_price"], updated.json()["item_name"]) == ("15.00", "Lamp")

    assert client.delete(url, headers=ADMIN).status_code == 204
    assert client.get(url, headers=ADMIN).json()["is_active"] is False
    assert "LMP-1" not in [p["sku"] for p in client.get(PRODUCTS, headers=ADMIN).json()]


@requires_db
def test_duplicate_sku_is_409():
    body = {"item_name": "Copy", "sku": "WID-001", "unit_price": "1.00"}
    assert client.post(PRODUCTS, headers=ADMIN, json=body).status_code == 409
    assert client.patch(f"{PRODUCTS}/2", headers=ADMIN, json={"sku": "WID-001"}).status_code == 409


@requires_db
@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
def test_missing_product_is_404(method):
    response = client.request(method, f"{PRODUCTS}/9999", headers=ADMIN, json={})
    assert response.status_code == 404
    assert response.json() == {"detail": "Product not found"}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"item_name": "", "sku": "A", "unit_price": "1.00"},
        {"item_name": "A", "sku": "A", "unit_price": "0"},
        {"item_name": "A", "sku": "A", "unit_price": "1.999"},
    ],
)
def test_invalid_product_is_422(body):
    response = client.post(PRODUCTS, headers=ADMIN, json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == "Validation failed"
    assert response.json()["errors"][0]["field"].startswith("body.")


def test_required_fields_cannot_be_set_to_null():
    assert client.patch(f"{PRODUCTS}/1", headers=ADMIN, json={"item_name": None}).status_code == 422
