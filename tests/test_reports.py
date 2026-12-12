import json
from datetime import date, timedelta

import pytest

from sales_analytics.reports import build_parser, run

START = date.today() - timedelta(days=90)
END = date.today()


def _args(tmp_path, *extra):
    return build_parser().parse_args(
        ["--period", f"{START}:{END}", "--output", str(tmp_path), *extra]
    )


def test_report_writes_all_files_and_executive_summary(test_db, query, tmp_path):
    assert run(_args(tmp_path)) == 0

    suffix = f"{START}_to_{END}"
    expected = {
        f"{name}_{suffix}.{ext}"
        for name in ("sales_summary", "top_products", "customers", "categories")
        for ext in ("csv", "json")
    } | {f"executive_summary_{suffix}.json"}
    assert {p.name for p in tmp_path.iterdir()} == expected

    summary = json.loads((tmp_path / f"executive_summary_{suffix}.json").read_text())
    orders, revenue = query(
        "SELECT COUNT(DISTINCT o.id), SUM(oi.quantity * oi.unit_price) "
        "FROM orders o JOIN order_items oi ON oi.order_id = o.id "
        "WHERE o.status = 'completed' AND o.order_date::date BETWEEN %s AND %s",
        (START, END),
    )[0]
    assert summary["total_orders"] == orders
    assert isinstance(summary["total_orders"], int)
    assert summary["total_revenue"] == pytest.approx(float(revenue))
    assert summary["top_category"]["revenue_rank"] == 1


def test_csv_only_format(test_db, tmp_path):
    assert run(_args(tmp_path, "--format", "csv")) == 0
    assert all(p.suffix in {".csv", ".json"} for p in tmp_path.iterdir())
    assert sum(p.suffix == ".csv" for p in tmp_path.iterdir()) == 4
    # Only the executive summary is JSON.
    assert sum(p.suffix == ".json" for p in tmp_path.iterdir()) == 1


def test_invalid_period_exits_with_2(tmp_path):
    args = build_parser().parse_args(["--period", "bad", "--output", str(tmp_path)])
    assert run(args) == 2


def test_missing_configuration_exits_with_1(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert run(_args(tmp_path)) == 1
