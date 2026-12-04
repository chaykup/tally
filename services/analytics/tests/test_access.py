"""Access control and input validation. None of these reach the database."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tally_common.testing import auth_header

client = TestClient(app)

REPORTS = [
    "/api/v1/reports/summary",
    "/api/v1/reports/revenue-by-month",
    "/api/v1/reports/top-products",
    "/api/v1/reports/order-lines",
    "/api/v1/reports/order-pipeline",
    "/api/v1/reports/order-cycle-times",
    "/api/v1/reports/order-status-changes",
    "/api/v1/reports/unpaid-invoices",
    "/api/v1/reports/low-stock",
    "/api/v1/reports/stock-levels",
    "/api/v1/reports/stock-movements",
]


def test_health():
    assert client.get("/health").json() == {"status": "ok", "service": "analytics"}


def test_every_report_route_is_listed_here():
    routes = {path for path in app.openapi()["paths"] if path.startswith("/api/v1/reports")}
    assert routes == set(REPORTS)


@pytest.mark.parametrize("path", REPORTS)
def test_reports_require_login(path):
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("path", REPORTS)
def test_reports_are_staff_only(path):
    assert client.get(path, headers=auth_header("customer")).status_code == 403


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/reports/revenue-by-month?start=2026-03-01&end=2026-01-01",
        "/api/v1/reports/top-products?start=2026-03-01&end=2026-01-01",
        "/api/v1/reports/stock-levels?start=2026-03-01&end=2026-01-01",
        "/api/v1/reports/stock-levels?start=2024-01-01&end=2026-01-01",   # longer than 366 days
        "/api/v1/reports/top-products?limit=0",
        "/api/v1/reports/top-products?sort_by=price",
        "/api/v1/reports/order-lines?status=shipped",
        "/api/v1/reports/order-lines?limit=5000",
        "/api/v1/reports/stock-movements?reason=stolen",
        "/api/v1/reports/stock-movements?start=not-a-date",
    ],
)
def test_bad_parameters_are_422(path):
    assert client.get(path, headers=auth_header("sales")).status_code == 422
