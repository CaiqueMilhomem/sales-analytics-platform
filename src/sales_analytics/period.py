"""
Parsing of the `period` parameter. Shared by the report CLI and the API so the
date-range rules live in a single place instead of being reimplemented twice.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta


@dataclass
class Period:
    start: date
    end: date


def resolve_period(value: str) -> Period:
    """
    Converts the period parameter into a date range. Accepts shortcuts
    (last-Nd, current-month, current-year) or an explicit range
    'YYYY-MM-DD:YYYY-MM-DD'.
    """
    today = date.today()

    if ":" in value:
        start_str, end_str = value.split(":", 1)
        start = datetime.strptime(start_str, "%Y-%m-%d").date()
        end = datetime.strptime(end_str, "%Y-%m-%d").date()
        return Period(start, end)

    if value == "current-month":
        return Period(today.replace(day=1), today)

    if value == "current-year":
        return Period(today.replace(month=1, day=1), today)

    if value.startswith("last-") and value.endswith("d"):
        days = int(value[len("last-") : -1])
        return Period(today - timedelta(days=days), today)

    raise ValueError(
        f"invalid period: '{value}'. Use 'last-Nd', 'current-month', "
        "'current-year' or 'YYYY-MM-DD:YYYY-MM-DD'."
    )
