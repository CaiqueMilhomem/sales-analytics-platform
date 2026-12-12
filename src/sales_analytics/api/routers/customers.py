"""Customer route: ranking by revenue for a period."""

from fastapi import APIRouter, Query

from sales_analytics import metrics
from sales_analytics.api.dependencies import PeriodDep
from sales_analytics.api.schemas import TopCustomer

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("/top", response_model=list[TopCustomer])
def top_customers(
    period: PeriodDep,
    limit: int = Query(10, ge=1, le=100, description="Number of customers returned"),
):
    # fn_customer_revenue has no limit parameter: it already returns every
    # customer sorted by revenue (descending), so the "top N" cut happens here
    # on the DataFrame.
    df = metrics.customer_revenue(period.start, period.end)
    return df.head(limit).to_dict(orient="records")
