"""Shared fixtures.

Database tests create throw-away databases on the server pointed to by DATABASE_URL
(docker compose `db` service locally, a Postgres service container in CI), apply
sql/01..06 and point the application at them. The development database is never touched.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg2
import pytest
from fastapi.testclient import TestClient
from psycopg2.extensions import make_dsn

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
SCHEMA_FILES = sorted(SQL_DIR.glob("0[1-6]_*.sql"))
DEFAULT_URL = "postgresql://sales:sales@localhost:5433/sales_analytics"


def server_url() -> str:
    return os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL") or DEFAULT_URL


def create_database(name: str) -> str:
    """(Re)create database `name`, apply the schema scripts and return its DSN."""
    admin_dsn = make_dsn(server_url(), dbname="postgres")
    conn = psycopg2.connect(admin_dsn)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        cur.execute(f'CREATE DATABASE "{name}"')
    conn.close()

    dsn = make_dsn(server_url(), dbname=name)
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    with conn.cursor() as cur:
        for path in SCHEMA_FILES:
            cur.execute(path.read_text(encoding="utf-8"))
    conn.close()
    return dsn


def drop_database(name: str) -> None:
    conn = psycopg2.connect(make_dsn(server_url(), dbname="postgres"))
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    conn.close()


@pytest.fixture(scope="session")
def test_db() -> Iterator[str]:
    """Seeded database used by the API/report tests (read-only for them)."""
    name = "sales_analytics_test"
    dsn = create_database(name)
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = dsn
    yield dsn
    if previous is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = previous
    drop_database(name)


@pytest.fixture(scope="session")
def query(test_db: str):
    """Run an independent SQL query against the test database (expected values)."""

    def _query(sql: str, params: tuple = ()) -> list[tuple]:
        conn = psycopg2.connect(test_db)
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchall()
        finally:
            conn.close()

    return _query


@pytest.fixture(scope="session")
def client(test_db: str) -> TestClient:
    from sales_analytics.api.main import app

    return TestClient(app)


@pytest.fixture(autouse=True)
def clear_fx_cache():
    from sales_analytics import fx

    fx._cache.clear()
    yield
    fx._cache.clear()
