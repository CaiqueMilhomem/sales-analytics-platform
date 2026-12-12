"""Sales routes: summary for a period, top products and category ranking."""

from fastapi import APIRouter, Query

from sales_analytics import fx, metrics
from sales_analytics.api.dependencies import CurrencyDep, PeriodDep
from sales_analytics.api.schemas import CategoryRevenue, SalesSummary, SalesSummaryFx, TopProduct

router = APIRouter(prefix="/sales", tags=["sales"])


# Routes use plain `def`, not `async def`: metrics.* makes blocking database
# calls through psycopg2 (no async support), and FastAPI already runs sync
# routes in a threadpool. Using `async def` here would block the whole event
# loop on every query.
@router.get("/summary", response_model=SalesSummary)
def sales_summary(period: PeriodDep):
    df = metrics.sales_summary(period.start, period.end)
    row = df.iloc[0].to_dict()
    return {"period": {"start": period.start, "end": period.end}, **row}


@router.get("/top-products", response_model=list[TopProduct])
def top_products(
    period: PeriodDep,
    limit: int = Query(10, ge=1, le=100, description="Number of products returned"),
):
    df = metrics.top_products_by_revenue(period.start, period.end, limit)
    return df.to_dict(orient="records")


@router.get("/by-category", response_model=list[CategoryRevenue])
def sales_by_category(period: PeriodDep):
    df = metrics.category_revenue_ranking(period.start, period.end)
    return df.to_dict(orient="records")


@router.get("/summary/fx", response_model=SalesSummaryFx)
def sales_summary_fx(period: PeriodDep, currency: CurrencyDep):
    """Sales summary for the period, converted to `currency` at the current rate."""
    df = metrics.sales_summary(period.start, period.end)
    row = df.iloc[0].to_dict()

    fx_rate = fx.get_rate(currency)
    # fx_rate.rate is how many BRL one unit of the currency is worth, so the
    # BRL -> foreign currency conversion is a division, not a multiplication.
    factor = fx_rate.rate or None

    return {
        "period": {"start": period.start, "end": period.end},
        "total_orders": row["total_orders"],
        "total_revenue_brl": row["total_revenue"],
        "total_revenue_converted": round(row["total_revenue"] / factor, 2) if factor else 0.0,
        "avg_ticket_brl": row["avg_ticket"],
        "avg_ticket_converted": round(row["avg_ticket"] / factor, 2) if factor else 0.0,
        "total_items": row["total_items"],
        "fx_rate": {
            "base_currency": fx_rate.base_currency,
            "quote_currency": fx_rate.quote_currency,
            "rate": fx_rate.rate,
            "from_cache": fx_rate.from_cache,
            "stale": fx_rate.stale,
        },
    }
