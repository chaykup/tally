"""401 and 403 for every route. None of these reach the database."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tally_common.testing import auth_header

client = TestClient(app)

ROUTES = [
    (method.upper(), path)
    for path, operations in app.openapi()["paths"].items()
    if path != "/health"
    for method in operations
]
ADMIN_ROUTES = [(method, path) for method, path in ROUTES if method != "GET"]


def url(path: str) -> str:
    return path.replace("{item_id}", "1").replace("{warehouse_id}", "1")


def test_routes_are_versioned():
    assert ROUTES and all(path.startswith("/api/v1/") for _, path in ROUTES)


@pytest.mark.parametrize("method,path", ROUTES)
def test_login_is_required(method, path):
    assert client.request(method, url(path), json={}).status_code == 401


@pytest.mark.parametrize("role", ["sales", "customer"])
@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
def test_changes_are_admin_only(method, path, role):
    assert client.request(method, url(path), headers=auth_header(role), json={}).status_code == 403
