from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tally_common.security import create_access_token
from tally_common.testing import auth_header, requires_db

client = TestClient(app)
API = "/api/v1"
SALES, CUSTOMER = auth_header("sales"), auth_header("customer")


@pytest.fixture
def order_id():
    """A new pending order for 2 widgets at 9.99."""
    response = client.post(
        f"{API}/orders",
        headers=CUSTOMER,
        json={
            "customer_id": 1,
            "delivery_address": "1 Invoice St",
            "items": [{"item_id": 1, "warehouse_id": 1, "quantity": 2}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["order_id"]


def confirm(order_id):
    url = f"{API}/orders/{order_id}/status"
    assert client.patch(url, headers=SALES, json={"status": "confirmed"}).status_code == 200


def invoice(order_id, **fields):
    return client.post(f"{API}/invoices", headers=SALES, json={"order_id": order_id, **fields})


@requires_db
def test_order_to_cash(order_id):
    assert invoice(order_id).status_code == 409  # still pending
    confirm(order_id)

    created = invoice(order_id)
    assert created.status_code == 201
    assert (created.json()["amount"], created.json()["status"]) == ("19.98", "unpaid")
    assert client.get(f"{API}/orders/{order_id}", headers=SALES).json()["status"] == "invoiced"
    assert invoice(order_id).status_code == 409  # one invoice per order

    url = f"{API}/invoices/{created.json()['invoice_id']}"
    assert client.get(url, headers=CUSTOMER).status_code == 200  # their own invoice
    paid = client.patch(url, headers=SALES, json={"status": "paid"})
    assert paid.json()["status"] == "paid" and paid.json()["paid_at"]
    assert client.patch(url, headers=SALES, json={"status": "void"}).status_code == 409


@requires_db
def test_due_date_cannot_be_in_the_past(order_id):
    confirm(order_id)
    assert invoice(order_id, due_date=str(date.today() - timedelta(days=5))).status_code == 422


@requires_db
def test_list_filters_by_status():
    invoices = client.get(f"{API}/invoices?status=unpaid", headers=CUSTOMER).json()
    assert "INV-0001" in [i["invoice_number"] for i in invoices]
    assert {i["status"] for i in invoices} == {"unpaid"}


@requires_db
def test_invoices_are_hidden_from_other_customers():
    stranger = client.get(f"{API}/invoices", headers=other_customer())
    assert stranger.status_code == 200 and stranger.json() == []
    assert client.get(f"{API}/invoices/1", headers=other_customer()).status_code == 404


def other_customer():
    return {"Authorization": f"Bearer {create_access_token(999, 'other@tally.test', 'customer')}"}


@requires_db
def test_address_can_change_only_while_pending(order_id):
    url = f"{API}/orders/{order_id}"
    changed = client.patch(url, headers=CUSTOMER, json={"delivery_address": "2 New Rd"})
    assert changed.json()["delivery_address"] == "2 New Rd"
    confirm(order_id)
    assert client.patch(url, headers=CUSTOMER, json={"delivery_address": "3 Late Ln"}).status_code == 409


@pytest.mark.parametrize("method,path", [("POST", "/invoices"), ("PATCH", "/invoices/1")])
def test_invoice_changes_are_staff_only(method, path):
    assert client.request(method, API + path, json={}).status_code == 401
    assert client.request(method, API + path, headers=CUSTOMER, json={}).status_code == 403
