from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tally_common.testing import auth_header, requires_db

client = TestClient(app)
CUSTOMERS = "/api/v1/customers"
ADMIN, SALES, CUSTOMER = auth_header("admin"), auth_header("sales"), auth_header("customer")


def new_customer(**overrides):
    return {"customer_name": "Globex", "email": f"{uuid4().hex}@globex.test", **overrides}


def test_health():
    assert client.get("/health").json() == {"status": "ok", "service": "transactions"}


@requires_db
def test_sales_rep_sees_own_customers():
    response = client.get(CUSTOMERS, headers=SALES)
    assert response.status_code == 200
    assert "Acme Corp" in [c["customer_name"] for c in response.json()]
    assert {c["sales_rep_id"] for c in response.json()} == {2}


def test_customers_cannot_list_customers():
    assert client.get(CUSTOMERS, headers=CUSTOMER).status_code == 403


@requires_db
def test_customer_reads_only_their_own_profile():
    mine = client.get(f"{CUSTOMERS}/me", headers=CUSTOMER)
    assert mine.json()["customer_id"] == 1
    assert client.get(f"{CUSTOMERS}/1", headers=CUSTOMER).json() == mine.json()

    other = client.post(CUSTOMERS, headers=SALES, json=new_customer()).json()
    assert client.get(f"{CUSTOMERS}/{other['customer_id']}", headers=CUSTOMER).status_code == 404


@requires_db
def test_customer_lifecycle():
    created = client.post(CUSTOMERS, headers=SALES, json=new_customer(sales_rep_id=1))
    assert created.status_code == 201
    assert created.json()["sales_rep_id"] == 2  # reps always get the account themselves
    url = f"{CUSTOMERS}/{created.json()['customer_id']}"

    assert client.patch(url, headers=SALES, json={"phone": "555-0100"}).json()["phone"] == "555-0100"
    assert client.patch(url, headers=SALES, json={"sales_rep_id": 2}).status_code == 403
    assert client.delete(url, headers=SALES).status_code == 204
    assert client.get(url, headers=SALES).status_code == 404


@requires_db
def test_conflicts_are_409():
    duplicate = new_customer(email="orders@acme.test")
    assert client.post(CUSTOMERS, headers=SALES, json=duplicate).status_code == 409
    assert client.delete(f"{CUSTOMERS}/1", headers=ADMIN).status_code == 409  # has orders


@requires_db
@pytest.mark.parametrize(
    "overrides",
    [
        {},                                    # admins must choose a rep
        {"sales_rep_id": 3},                   # not a sales user
        {"sales_rep_id": 2, "user_id": 1},     # not a customer login
        {"sales_rep_id": 2, "email": "nope"},
    ],
)
def test_invalid_customer_is_422(overrides):
    assert client.post(CUSTOMERS, headers=ADMIN, json=new_customer(**overrides)).status_code == 422
