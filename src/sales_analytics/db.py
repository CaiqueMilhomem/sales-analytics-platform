"""
PostgreSQL connection layer. Centralized here so no other module needs to know
how to open/close a connection or how to build the call to a stored function.
"""

import logging
import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extensions
from dotenv import load_dotenv
from psycopg2 import sql

load_dotenv()

logger = logging.getLogger(__name__)

# Postgres NUMERIC arrives through psycopg2 as decimal.Decimal, which pandas
# does not serialize to JSON. Registering this cast turns it into float as soon
# as the connection is created: fine for reporting, but do not use this
# connection for financial calculations that need exact decimal precision.
_DEC2FLOAT = psycopg2.extensions.new_type(
    psycopg2.extensions.DECIMAL.values,
    "DEC2FLOAT",
    lambda value, cursor: float(value) if value is not None else None,
)
psycopg2.extensions.register_type(_DEC2FLOAT)


class MissingConfigurationError(RuntimeError):
    """DATABASE_URL is not set in the environment."""


@contextmanager
def connection():
    """
    Opens a Postgres connection and guarantees it is closed even if something
    fails along the way.

        with connection() as conn:
            ...
    """
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise MissingConfigurationError(
            "DATABASE_URL is not set. Run through docker compose (which sets it) or "
            "copy .env.example to .env."
        )

    conn = psycopg2.connect(database_url)
    logger.debug("Database connection opened")
    try:
        yield conn
    except Exception:
        conn.rollback()
        logger.exception("Error while using the connection, rolled back")
        raise
    finally:
        conn.close()
        logger.debug("Database connection closed")


def call_function(function_name: str, params: tuple) -> tuple[list[str], list[tuple]]:
    """
    Runs `SELECT * FROM function_name(...)` and returns (columns, rows).
    `function_name` never comes from external input (it is always called with
    fixed literals by the metrics module), but sql.Identifier is still used
    instead of an f-string: it is the safe way to compose dynamic SQL with
    psycopg2, even when the current risk is only theoretical.
    """
    query = sql.SQL("SELECT * FROM {function}({params})").format(
        function=sql.Identifier(function_name),
        params=sql.SQL(", ").join(sql.Placeholder() for _ in params),
    )

    with connection() as conn, conn.cursor() as cur:
        cur.execute(query, params)
        columns = [description[0] for description in cur.description]
        rows = cur.fetchall()

    logger.info("fn %s returned %d row(s)", function_name, len(rows))
    return columns, rows
