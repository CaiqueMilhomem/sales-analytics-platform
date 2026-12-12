"""
Wrappers around the sales stored functions (sql/03_metric_functions.sql).
Each function here calls one SQL function and returns the result as a
DataFrame, ready to be saved as CSV/JSON or combined into another report.
"""

from datetime import date

import pandas as pd

from sales_analytics.db import call_function


def sales_summary(start_date: date, end_date: date) -> pd.DataFrame:
    columns, rows = call_function("fn_sales_summary", (start_date, end_date))
    return pd.DataFrame(rows, columns=columns)


def top_products_by_revenue(start_date: date, end_date: date, limit: int = 10) -> pd.DataFrame:
    columns, rows = call_function("fn_top_products_by_revenue", (start_date, end_date, limit))
    return pd.DataFrame(rows, columns=columns)


def customer_revenue(
    start_date: date, end_date: date, customer_id: int | None = None
) -> pd.DataFrame:
    columns, rows = call_function("fn_customer_revenue", (start_date, end_date, customer_id))
    return pd.DataFrame(rows, columns=columns)


def category_revenue_ranking(start_date: date, end_date: date) -> pd.DataFrame:
    columns, rows = call_function("fn_category_revenue_ranking", (start_date, end_date))
    return pd.DataFrame(rows, columns=columns)
