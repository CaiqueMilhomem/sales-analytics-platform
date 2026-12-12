"""API routes tested end to end with TestClient against a real, seeded PostgreSQL.

Expected values are computed with independent SQL, not with the functions under test.
"""

from datetime import date, timedelta

import pytest

from sales_analytics import fx

START = date.today() - timedelta(days=365)
END = date.today()
PERIOD = f"{START.isoformat()}:{END.isoformat()}"

COMPLETED_IN_PERIOD = """
    FROM orders o JOIN order_items oi ON oi.order_id = o.id
    WHERE o.status = 'completed' AND o.order_date::date BETWEEN %s AND %s
"""


def test_health(client):
    assert client.get("/").json() == {"status": "ok", "service": "sales-analytics-api"}


def test_sales_summary_matches_independent_sql(client, query):
    body = client.get("/sales/summary", params={"period": PERIOD}).json()
    orders, revenue, items = query(
        "SELECT COUNT(DISTINCT o.id), SUM(oi.quantity * oi.unit_price), SUM(oi.quantity)"
        + COMPLETED_IN_PERIOD,
        (START, END),
    )[0]

    assert body["period"] == {"start": START.isoformat(), "end": END.isoformat()}
    assert body["total_orders"] == orders > 0
    assert body["total_revenue"] == pytest.approx(float(revenue))
    assert body["total_items"] == items
    assert body["avg_ticket"] == pytest.approx(round(float(revenue) / orders, 2))


def test_top_products_sorted_and_limited(client, query):
    body = client.get("/sales/top-products", params={"period": PERIOD, "limit": 5}).json()
    revenues = [p["revenue"] for p in body]

    assert len(body) == 5
    assert revenues == sorted(revenues, reverse=True)
    best = query(
        "SELECT oi.product_id, SUM(oi.quantity * oi.unit_price) r"
        + COMPLETED_IN_PERIOD
        + " GROUP BY 1 ORDER BY r DESC LIMIT 1",
        (START, END),
    )[0]
    assert body[0]["product_id"] == best[0]
    assert body[0]["revenue"] == pytest.approx(float(best[1]))


def test_categories_add_up_to_summary(client):
    categories = client.get("/sales/by-category", params={"period": PERIOD}).json()
    summary = client.get("/sales/summary", params={"period": PERIOD}).json()

    assert [c["revenue_rank"] for c in categories] == list(range(1, len(categories) + 1))
    assert len(categories) == 8
    assert sum(c["total_revenue"] for c in categories) == pytest.approx(summary["total_revenue"])


def test_top_customers(client):
    body = client.get("/customers/top", params={"period": PERIOD, "limit": 3}).json()
    revenues = [c["total_revenue"] for c in body]

    assert len(body) == 3
    assert revenues == sorted(revenues, reverse=True)
    for c in body:
        assert c["avg_ticket"] == pytest.approx(round(c["total_revenue"] / c["total_orders"], 2))


def test_empty_period_returns_zeros(client):
    body = client.get("/sales/summary", params={"period": "2000-01-01:2000-01-31"}).json()
    assert (body["total_orders"], body["total_revenue"], body["total_items"]) == (0, 0, 0)


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/sales/summary", {"period": "yesterday"}),
        ("/sales/top-products", {"limit": 0}),
        ("/sales/top-products", {"limit": 101}),
        ("/customers/top", {"period": "2025-02-30:2025-03-01"}),
        ("/sales/summary/fx", {"currency": "US1"}),
    ],
)
def test_invalid_parameters_return_422(client, path, params):
    assert client.get(path, params=params).status_code == 422


def test_summary_fx_converts_with_the_rate(client, monkeypatch):
    monkeypatch.setattr(
        fx, "get_rate", lambda c: fx.FxRate(c, "BRL", 5.0, fetched_at=0.0, from_cache=True)
    )
    summary = client.get("/sales/summary", params={"period": PERIOD}).json()
    body = client.get("/sales/summary/fx", params={"period": PERIOD, "currency": "eur"}).json()

    assert body["fx_rate"] == {
        "base_currency": "EUR",
        "quote_currency": "BRL",
        "rate": 5.0,
        "from_cache": True,
        "stale": False,
    }
    assert body["total_revenue_brl"] == summary["total_revenue"]
    assert body["total_revenue_converted"] == round(summary["total_revenue"] / 5.0, 2)
    assert body["avg_ticket_converted"] == round(summary["avg_ticket"] / 5.0, 2)


def test_summary_fx_returns_503_when_fx_unavailable(client, monkeypatch):
    def unavailable(currency):
        raise fx.FxUnavailableError("FX API down and nothing cached")

    monkeypatch.setattr(fx, "get_rate", unavailable)
    response = client.get("/sales/summary/fx")
    assert response.status_code == 503
    assert "FX API down" in response.json()["detail"]


def test_missing_database_url_returns_500_with_clear_message(client, monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    response = client.get("/sales/summary")
    assert response.status_code == 500
    assert "DATABASE_URL is not set" in response.json()["detail"]
