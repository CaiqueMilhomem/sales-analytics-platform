"""Staging -> model reconciliation (sql/06_reconciliation.sql) with the sample load in sql/07."""

from collections.abc import Iterator

import psycopg2
import pytest

from .conftest import SQL_DIR, create_database, drop_database

SAMPLE_LOAD = (SQL_DIR / "07_staging_sample.sql").read_text(encoding="utf-8")


@pytest.fixture
def conn() -> Iterator[psycopg2.extensions.connection]:
    name = "sales_analytics_test_reconciliation"
    connection = psycopg2.connect(create_database(name))
    connection.autocommit = True
    yield connection
    connection.close()
    drop_database(name)


def _exec(conn, sql: str):
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall() if cur.description else None


def _reconcile(conn) -> tuple[int, int, int, int]:
    return _exec(conn, "SELECT inserted, updated, skipped, errors FROM fn_reconcile_staging()")[0]


def _staging_counts(conn) -> tuple[int, int]:
    return _exec(
        conn,
        "SELECT (SELECT COUNT(*) FROM orders WHERE order_number LIKE 'ORD-STG-%'), "
        "(SELECT COUNT(*) FROM order_items oi JOIN orders o ON o.id = oi.order_id "
        " WHERE o.order_number LIKE 'ORD-STG-%')",
    )[0]


def test_first_load_inserts_new_and_existing_and_flags_errors(conn):
    customers_before = _exec(conn, "SELECT COUNT(*) FROM customers")[0][0]
    _exec(conn, SAMPLE_LOAD)

    assert _reconcile(conn) == (2, 0, 0, 1)
    assert _staging_counts(conn) == (2, 3)
    # Only ORD-STG-0002 creates a customer (ORD-STG-0001 reuses customer 1; 0003 fails).
    assert _exec(conn, "SELECT COUNT(*) FROM customers")[0][0] == customers_before + 1
    assert _exec(conn, "SELECT COUNT(*) FROM products WHERE sku = 'SKU-NEW001'")[0][0] == 1
    error = _exec(
        conn,
        "SELECT order_number, error_message FROM stg_orders WHERE processing_status = 'error'",
    )
    assert error[0][0] == "ORD-STG-0003"
    assert "without a name" in error[0][1]


def test_reloading_the_same_load_is_idempotent(conn):
    _exec(conn, SAMPLE_LOAD)
    _reconcile(conn)
    _exec(conn, SAMPLE_LOAD)  # the same file arrives again

    assert _reconcile(conn) == (0, 2, 0, 1)
    assert _staging_counts(conn) == (2, 3)  # nothing duplicated


def test_reconciling_again_without_new_rows_skips_everything(conn):
    _exec(conn, SAMPLE_LOAD)
    _reconcile(conn)

    assert _reconcile(conn) == (0, 0, 2, 0)
    assert _staging_counts(conn) == (2, 3)
