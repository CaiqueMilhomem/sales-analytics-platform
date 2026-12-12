from datetime import date, timedelta

import pytest

from sales_analytics.period import Period, resolve_period


def test_explicit_range():
    assert resolve_period("2025-01-01:2025-03-31") == Period(date(2025, 1, 1), date(2025, 3, 31))


def test_last_n_days():
    today = date.today()
    assert resolve_period("last-7d") == Period(today - timedelta(days=7), today)


def test_current_month_and_year():
    today = date.today()
    assert resolve_period("current-month") == Period(today.replace(day=1), today)
    assert resolve_period("current-year") == Period(today.replace(month=1, day=1), today)


@pytest.mark.parametrize("value", ["bad", "last-xd", "2025-13-01:2025-12-31", "yesterday"])
def test_invalid_values_raise(value):
    with pytest.raises(ValueError):
        resolve_period(value)
