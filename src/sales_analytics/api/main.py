"""
FastAPI application: exposes the sales metrics as HTTP endpoints. Run with:

    uvicorn sales_analytics.api.main:app --reload

(docker compose already starts it on http://localhost:8000).
"""

import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sales_analytics.api.routers import customers, sales
from sales_analytics.api.schemas import HealthCheck
from sales_analytics.db import MissingConfigurationError
from sales_analytics.fx import FxUnavailableError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("api")

app = FastAPI(
    title="Sales Analytics API",
    description="Sales metrics served from PostgreSQL stored functions.",
    version="1.0.0",
)

# CORS_ORIGINS accepts a comma-separated list (e.g. "https://my-dashboard.com,https://other.com").
# "*" (default) is convenient for local development but should be restricted to
# known domains in a real deployment. The API only exposes GET today, hence
# allow_methods is limited to it.
_origins = os.getenv("CORS_ORIGINS", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _origins == "*" else [o.strip() for o in _origins.split(",")],
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(sales.router)
app.include_router(customers.router)


@app.exception_handler(MissingConfigurationError)
def _missing_configuration_handler(request: Request, exc: MissingConfigurationError):
    logger.error(str(exc))
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.exception_handler(FxUnavailableError)
def _fx_unavailable_handler(request: Request, exc: FxUnavailableError):
    # 503 (not 500): the problem is the external FX API, not a local bug.
    logger.error(str(exc))
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(Exception)
def _unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error while processing %s", request.url.path)
    return JSONResponse(
        status_code=500, content={"detail": "Internal error while querying the data."}
    )


@app.get("/", response_model=HealthCheck, tags=["health"])
def health_check():
    return {"status": "ok", "service": "sales-analytics-api"}
