"""Pydantic response schemas: the contract of each endpoint."""

from datetime import date

from pydantic import BaseModel


class QueriedPeriod(BaseModel):
    start: date
    end: date


class SalesSummary(BaseModel):
    period: QueriedPeriod
    total_orders: int
    total_revenue: float
    avg_ticket: float
    total_items: int


class TopProduct(BaseModel):
    product_id: int
    product_name: str
    category: str
    quantity_sold: int
    revenue: float


class TopCustomer(BaseModel):
    customer_id: int
    customer_name: str
    total_orders: int
    total_revenue: float
    avg_ticket: float


class CategoryRevenue(BaseModel):
    category: str
    total_revenue: float
    revenue_rank: int


class HealthCheck(BaseModel):
    status: str
    service: str


class FxQuote(BaseModel):
    base_currency: str
    quote_currency: str
    rate: float
    from_cache: bool
    stale: bool


class SalesSummaryFx(BaseModel):
    period: QueriedPeriod
    total_orders: int
    total_revenue_brl: float
    total_revenue_converted: float
    avg_ticket_brl: float
    avg_ticket_converted: float
    total_items: int
    fx_rate: FxQuote
