"""Dependencies shared by the routes."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query

from sales_analytics import fx
from sales_analytics.period import Period, resolve_period


def get_period(
    period: Annotated[
        str,
        Query(description="last-Nd, current-month, current-year or YYYY-MM-DD:YYYY-MM-DD"),
    ] = "last-30d",
) -> Period:
    """Validates and converts the `period` parameter with the same rule as the CLI."""
    try:
        return resolve_period(period)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


PeriodDep = Annotated[Period, Depends(get_period)]


def get_currency(
    currency: Annotated[str, Query(description="3-letter ISO code, e.g. USD, EUR, GBP")] = "USD",
) -> str:
    """Validates the currency code before any call to the external API."""
    try:
        return fx.normalize_currency_code(currency)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


CurrencyDep = Annotated[str, Depends(get_currency)]
