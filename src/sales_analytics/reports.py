"""
Automation entry point: calls the sales stored functions, saves the results as
CSV/JSON and builds a consolidated executive summary. Meant to run from
cron/a scheduler, e.g.:

    sales-report --period last-30d --format both

Exit codes: 0 = success, 1 = configuration/connection/query error,
2 = invalid command-line argument.
"""

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from sales_analytics import metrics
from sales_analytics.db import MissingConfigurationError
from sales_analytics.period import Period, resolve_period

logger = logging.getLogger("sales_report")

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "data" / "reports"


def build_executive_summary(
    period: Period,
    summary: pd.DataFrame,
    top_products: pd.DataFrame,
    customers: pd.DataFrame,
    categories: pd.DataFrame,
) -> dict:
    """Consolidates the four reports into a single high-level summary."""
    # to_dict(orient="records") keeps each column's dtype; iloc[0] would upcast the
    # whole row to float (e.g. total_orders 1743 -> 1743.0 in the JSON).
    summary_row = summary.to_dict(orient="records")[0] if not summary.empty else {}
    top_product = top_products.to_dict(orient="records")[0] if not top_products.empty else None
    top_category = categories.to_dict(orient="records")[0] if not categories.empty else None

    return {
        "period": {"start": period.start.isoformat(), "end": period.end.isoformat()},
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_orders": summary_row.get("total_orders"),
        "total_revenue": summary_row.get("total_revenue"),
        "avg_ticket": summary_row.get("avg_ticket"),
        "total_items": summary_row.get("total_items"),
        "top_product": top_product,
        "top_category": top_category,
        "customers_in_period": len(customers),
    }


def save(df: pd.DataFrame, base_path: Path, formats: list[str]) -> None:
    if "csv" in formats:
        path = base_path.with_suffix(".csv")
        df.to_csv(path, index=False, encoding="utf-8")
        logger.info("Report saved: %s", path)
    if "json" in formats:
        path = base_path.with_suffix(".json")
        df.to_json(path, orient="records", indent=2, force_ascii=False)
        logger.info("Report saved: %s", path)


def run(args: argparse.Namespace) -> int:
    try:
        period = resolve_period(args.period)
    except ValueError as exc:
        logger.error(str(exc))
        return 2

    formats = ["csv", "json"] if args.format == "both" else [args.format]
    output_dir = Path(args.output) if args.output else DEFAULT_OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        summary = metrics.sales_summary(period.start, period.end)
        top_products = metrics.top_products_by_revenue(period.start, period.end, args.top)
        customers = metrics.customer_revenue(period.start, period.end, args.customer_id)
        categories = metrics.category_revenue_ranking(period.start, period.end)
    except MissingConfigurationError as exc:
        logger.error(str(exc))
        return 1
    except Exception:
        logger.exception("Failed to query the metrics from the database")
        return 1

    suffix = f"{period.start.isoformat()}_to_{period.end.isoformat()}"
    save(summary, output_dir / f"sales_summary_{suffix}", formats)
    save(top_products, output_dir / f"top_products_{suffix}", formats)
    save(customers, output_dir / f"customers_{suffix}", formats)
    save(categories, output_dir / f"categories_{suffix}", formats)

    executive_summary = build_executive_summary(
        period, summary, top_products, customers, categories
    )
    summary_path = output_dir / f"executive_summary_{suffix}.json"
    summary_path.write_text(
        json.dumps(executive_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logger.info("Executive summary saved: %s", summary_path)

    logger.info(
        "Period %s to %s: %s order(s), revenue BRL %.2f",
        period.start,
        period.end,
        executive_summary["total_orders"] or 0,
        executive_summary["total_revenue"] or 0.0,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generates sales reports from the Postgres stored functions."
    )
    parser.add_argument(
        "--period",
        default="last-30d",
        help="last-Nd, current-month, current-year or YYYY-MM-DD:YYYY-MM-DD (default: last-30d)",
    )
    parser.add_argument(
        "--format",
        choices=["csv", "json", "both"],
        default="both",
        help="Output format of the reports (default: both)",
    )
    parser.add_argument(
        "--top", type=int, default=10, help="Number of products in the ranking (default: 10)"
    )
    parser.add_argument(
        "--customer-id", type=int, default=None, help="Filter the customer report by one id"
    )
    parser.add_argument("--output", help="Output folder (default: data/reports)")
    parser.add_argument("--verbose", action="store_true", help="Enable DEBUG logs")
    return parser


def main() -> None:
    args = build_parser().parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    sys.exit(run(args))


if __name__ == "__main__":
    main()
