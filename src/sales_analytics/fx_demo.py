"""
Shows fx.py working outside the API: fetches the sales summary for the given
period and prints the revenue converted to the chosen currency.

    fx-demo --period last-30d --currency USD

Exit codes: 0 = success, 1 = configuration/database/FX error,
2 = invalid command-line argument.
"""

import argparse
import logging
import sys

from sales_analytics import metrics
from sales_analytics.db import MissingConfigurationError
from sales_analytics.fx import FxUnavailableError, get_rate
from sales_analytics.period import resolve_period

logger = logging.getLogger("fx_demo")


def main() -> int:
    parser = argparse.ArgumentParser(description="Demonstrates the exchange-rate integration.")
    parser.add_argument("--period", default="last-30d")
    parser.add_argument("--currency", default="USD")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    try:
        period = resolve_period(args.period)
    except ValueError as exc:
        logger.error(str(exc))
        return 2

    try:
        summary = metrics.sales_summary(period.start, period.end)
    except MissingConfigurationError as exc:
        logger.error(str(exc))
        return 1
    except Exception:
        logger.exception("Failed to query the sales summary from the database")
        return 1

    try:
        fx_rate = get_rate(args.currency)
    except (ValueError, FxUnavailableError) as exc:
        logger.error(str(exc))
        return 1

    row = summary.iloc[0]
    converted_revenue = row["total_revenue"] / fx_rate.rate

    source = "cache" if fx_rate.from_cache else "API"
    warning = " -- STALE (fallback)" if fx_rate.stale else ""

    print(f"Period:              {period.start} to {period.end}")
    print(f"Revenue (BRL):       {row['total_revenue']:.2f}")
    print(f"Rate {fx_rate.base_currency}->BRL:       {fx_rate.rate:.4f} (via {source}){warning}")
    print(f"Converted revenue:   {fx_rate.base_currency} {converted_revenue:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
