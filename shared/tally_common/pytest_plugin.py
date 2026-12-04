"""Gives each pytest run its own throwaway database, so tests never touch real data.

Loaded by every service's pytest.ini. With TEST_ADMIN_DATABASE_URL set (docker-compose, CI and
manage.py do this), it creates a new database, loads db/ddl.sql and db/local/seed.sql, points
the service at it, and drops it afterwards. Without it, tests that need a database are skipped.
"""

import os
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

DB_DIR = Path(__file__).resolve().parents[2] / "db"
UNUSED_URL = "postgresql://unused@localhost/unused"
_created: list[str] = []


def _admin_url(database: str | None = None) -> str:
    url = make_url(os.environ["TEST_ADMIN_DATABASE_URL"])
    if database:
        url = url.set(database=database)
    return url.render_as_string(hide_password=False)


def pytest_configure(config):
    os.environ["JWT_SECRET"] = "tests-only-secret-at-least-32-bytes-long"
    os.environ.pop("REDIS_URL", None)

    if os.environ.get("TEST_ADMIN_DATABASE_URL") and not os.environ.get("TEST_DATABASE_URL"):
        name = f"tally_pytest_{uuid.uuid4().hex[:12]}"
        with psycopg.connect(_admin_url(), autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        _created.append(name)
        with psycopg.connect(_admin_url(name), autocommit=True) as conn:
            for script in ("ddl.sql", "local/seed.sql"):
                conn.execute((DB_DIR / script).read_text())
        service_url = make_url(os.environ["DATABASE_URL"]).set(database=name)
        os.environ["TEST_DATABASE_URL"] = service_url.render_as_string(hide_password=False)

    os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", UNUSED_URL)


def pytest_unconfigure(config):
    while _created:
        with psycopg.connect(_admin_url(), autocommit=True) as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(_created.pop()))
            )
