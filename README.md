# sales-analytics-platform

[![CI](https://github.com/CaiqueMilhomem/sales-analytics-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/CaiqueMilhomem/sales-analytics-platform/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

End-to-end e-commerce sales analytics: **SQL → Python → FastAPI**. Business rules live in
PostgreSQL stored functions. Python turns them into scheduled CSV/JSON reports, and a FastAPI
service exposes the same metrics over HTTP, with live currency conversion. An idempotent
staging → model **reconciliation** ingests external loads without duplicating anything.

```bash
docker compose up -d --build
docker compose exec api sales-report --period last-365d
curl "http://localhost:8000/sales/summary?period=last-365d"   # or open http://localhost:8000/docs
```

## Results

Measured on a fresh `docker compose` stack (laptop: Core i5-1135G7, 8 GB RAM, Docker Desktop)
with [`benchmarks/measure.py`](benchmarks/measure.py). Full output:
[docs/benchmark_results.md](docs/benchmark_results.md).

| What | Result |
|---|---|
| Seeded dataset (deterministic) | 300 customers · 40 products · **4,000 orders** (3,702 completed) · **10,118 order items** |
| API latency, period of 365 days | p50 **26–40 ms**, p95 **49–87 ms** across the 5 metric routes (200 sequential requests each); health check 1.6 ms |
| Batch report (`sales-report --period last-365d`) | **0.15 s**, 9 files (4 reports × CSV + JSON, plus the executive summary) |
| Reconciliation, first load | 2 orders inserted, 1 flagged as error (missing customer name) in 12 ms |
| Same load again | **0 duplicates**: 2 updated, counts unchanged (idempotent) |
| Re-run without new rows | 2 skipped, 0 changes |
| Tests | 33 pytest tests (routes via `TestClient` on a real PostgreSQL, reports, FX cache/fallback, reconciliation), green in CI |

## The problem

An online store needs sales metrics on a routine basis: revenue per period, best-selling
products, average ticket per customer, category ranking, sometimes converted to another
currency. It also needs to ingest order extracts from external systems without creating
duplicates. This project solves both end to end:

- **PostgreSQL** stores the data and owns the business rule (what counts as revenue) in stored
  functions, computed once, in the database.
- **Python** (`sales-report`) calls those functions, shapes the results with pandas and writes
  CSV/JSON reports that can be scheduled with cron.
- **FastAPI** exposes the same metrics as documented HTTP endpoints, so a dashboard never needs
  direct database access.
- **External API** (AwesomeAPI exchange rates) enriches the sales summary with currency
  conversion, with an in-memory cache and a stale-value fallback.
- **Ingestion and reconciliation** (`sql/04` to `sql/07`) land external loads in a staging table
  and reconcile them into the model by natural keys, idempotently.

## Architecture

```mermaid
flowchart LR
    Client["HTTP client<br/>(curl / browser / dashboard)"]

    subgraph API["FastAPI (sales_analytics.api)"]
        Routes["/sales/summary<br/>/sales/top-products<br/>/sales/by-category<br/>/sales/summary/fx<br/>/customers/top"]
    end

    subgraph PY["Python (sales_analytics)"]
        Metrics["metrics.py"]
        DB["db.py"]
        FX["fx.py<br/>(cache + fallback)"]
        CLI["sales-report / fx-demo<br/>(CLIs)"]
    end

    subgraph PG["PostgreSQL 16"]
        Functions["fn_sales_summary<br/>fn_top_products_by_revenue<br/>fn_customer_revenue<br/>fn_category_revenue_ranking"]
        Recon["stg_orders → fn_reconcile_staging<br/>→ customers / products / orders / order_items"]
    end

    External["AwesomeAPI<br/>(exchange rates)"]

    Client --> Routes
    Routes --> Metrics
    Routes -.-> FX
    CLI --> Metrics
    CLI -.-> FX
    Metrics --> DB --> Functions
    FX -.-> External
```

Each layer only knows the one below it: the API does not know how Postgres works, it calls
`metrics.py`. `metrics.py` knows nothing about HTTP, it returns DataFrames. The business rule
(what a "completed" order is, how the average ticket is computed) lives only in the database.
That separation lets the CLI and the API share the same code without duplicating logic.

## Quick start

Requirements: **Docker** (Docker Desktop on Windows/macOS). Nothing else.

```bash
docker compose up -d --build
```

- `db`: PostgreSQL 16. On first start it applies `sql/01` to `sql/06` (schema, deterministic
  seed, metric functions, natural keys, staging table, reconciliation function). Published on
  host port **5433**, so it does not clash with another local Postgres.
- `api`: FastAPI on **http://localhost:8000**. Interactive docs (Swagger) are at
  **http://localhost:8000/docs**.

```bash
docker compose exec api sales-report --period last-365d    # reports -> ./data/reports
docker compose exec api fx-demo --period last-30d --currency EUR
docker compose run --rm api pytest                           # tests
docker compose down -v                                       # stop and delete the database
```

The seed uses `setseed()`, so every fresh database has the same rows. Order dates are relative
to the day the database was created (the last 2 years), so period shortcuts such as
`last-365d` always return data.

## API

| Method | Route | Parameters |
|---|---|---|
| GET | `/` | health check |
| GET | `/sales/summary` | `period` |
| GET | `/sales/top-products` | `period`, `limit` (1–100, default 10) |
| GET | `/sales/by-category` | `period` |
| GET | `/sales/summary/fx` | `period`, `currency` (ISO code, default `USD`) |
| GET | `/customers/top` | `period`, `limit` (1–100, default 10) |

`period` accepts `last-Nd` (e.g. `last-30d`), `current-month`, `current-year` or an explicit
range `YYYY-MM-DD:YYYY-MM-DD`. Default: `last-30d`.

```bash
curl "http://localhost:8000/sales/top-products?period=current-year&limit=5"
curl "http://localhost:8000/sales/by-category?period=current-month"
curl "http://localhost:8000/customers/top?period=last-90d"
curl "http://localhost:8000/sales/summary/fx?period=last-30d&currency=USD"
```

Example `/sales/summary/fx` response (values depend on the period and on the live rate):

```json
{
  "period": { "start": "2026-11-01", "end": "2026-11-30" },
  "total_orders": 136,
  "total_revenue_brl": 436095.1,
  "total_revenue_converted": 75915.24,
  "avg_ticket_brl": 3206.58,
  "avg_ticket_converted": 558.2,
  "total_items": 996,
  "fx_rate": {
    "base_currency": "USD",
    "quote_currency": "BRL",
    "rate": 5.7445,
    "from_cache": true,
    "stale": false
  }
}
```

Errors: **422** for an invalid `period`, `limit` or `currency` (validated before any query);
**503** when the exchange-rate API fails and there is no cached rate; **500** with a clear
message when `DATABASE_URL` is missing.

## Report CLI

```bash
docker compose exec api sales-report --period current-year --format both --top 10
```

| Argument | Default | Description |
|---|---|---|
| `--period` | `last-30d` | Same values as the API |
| `--format` | `both` | `csv`, `json` or `both` |
| `--top` | `10` | Products in the ranking |
| `--customer-id` | all | Restrict the customer report to one id |
| `--output` | `data/reports` | Output folder (git-ignored) |
| `--verbose` | off | DEBUG logs |

It writes `sales_summary_*`, `top_products_*`, `customers_*`, `categories_*` and a consolidated
`executive_summary_*.json`. Exit codes for schedulers: `0` success, `1`
configuration/connection/query error, `2` invalid argument. Example cron entry:

```cron
0 6 * * * cd /path/to/sales-analytics-platform && docker compose exec -T api sales-report --period last-1d
```

## Ingestion and reconciliation

`sql/04` to `sql/07` implement an ingestion layer. An external load lands raw in a staging table
(`stg_orders`, no business rules, no foreign keys). The function `fn_reconcile_staging()` then
decides what to do with each order: create a new customer/product, update an existing order,
or flag an error. It uses the natural keys (`sku`, `tax_id`, `order_number`, `line_number`)
so nothing is ever duplicated. Each order runs in its own sub-transaction, so one bad order does
not block the rest of the load.

Try it against the running stack:

```bash
# load the sample (3 orders: existing customer/products, new ones, and one missing the customer name)
docker compose exec db psql -U sales -d sales_analytics -f /sql/07_staging_sample.sql
docker compose exec db psql -U sales -d sales_analytics -c "SELECT * FROM fn_reconcile_staging();"
#  inserted | updated | skipped | errors  ->  2 | 0 | 0 | 1

# same load again: nothing is duplicated
docker compose exec db psql -U sales -d sales_analytics -f /sql/07_staging_sample.sql
docker compose exec db psql -U sales -d sales_analytics -c "SELECT * FROM fn_reconcile_staging();"
#  0 | 2 | 0 | 1

# run again with nothing new in staging
docker compose exec db psql -U sales -d sales_analytics -c "SELECT * FROM fn_reconcile_staging();"
#  0 | 0 | 2 | 0
```

The failed order keeps its reason in `stg_orders.error_message`
(`new customer (tax_id 99988877766) without a name, requires manual review`). It is retried only
when a new load for the same `order_number` arrives.

## Technical decisions

- **Business rules in the database.** Metrics are stored functions, so the CLI, the API and any
  BI tool get the same numbers. Python never re-implements "what counts as revenue".
- **Price snapshot on the order line.** `order_items.unit_price` is the price charged at sale
  time, separate from the catalog price, so later price changes do not rewrite history.
- **Natural keys + `ON CONFLICT DO UPDATE`** make the reconciliation idempotent. Surrogate ids
  stay internal; external systems are matched by `order_number`, `sku` and `tax_id`.
- **Per-order sub-transactions** (`BEGIN … EXCEPTION` in PL/pgSQL): a bad record is rolled back
  and flagged, and the rest of the load goes through.
- **Schema evolution by migration.** Natural keys are added by `04_natural_keys.sql` (add
  nullable → backfill → `NOT NULL` + unique), the way you change a table that is already in use.
- **Sync routes on purpose.** psycopg2 is blocking, so routes are plain `def` and FastAPI runs
  them in its threadpool. `async def` would block the event loop.
- **Validation before I/O.** `period`, `limit` and `currency` are validated by FastAPI
  dependencies and return 422 before any database or external call.
- **FX cache with stale fallback.** Rates are cached per process (5 min TTL, thread-safe).
  If the external API fails, the last known rate is returned with `stale: true`. With no rate
  at all the route answers 503, not 500.
- **Composable SQL with `sql.Identifier`** instead of f-strings, even though function names are
  internal constants.
- **Deterministic seed** (`setseed`) so tests, benchmarks and screenshots are reproducible.
- **Tests on a real PostgreSQL.** The suite creates throw-away databases on the same server,
  applies the SQL scripts and checks API answers against independent SQL queries. The same
  suite runs in Docker locally and against a Postgres service container in CI.

## Known limitations

- **No connection pool.** Each request opens a new PostgreSQL connection, which accounts for most
  of the ~26–40 ms p50 latency. A `psycopg_pool` / `ThreadedConnectionPool` is the next step.
- **Money as float in the API.** NUMERIC values are converted to float for JSON/pandas. That is
  fine for reporting but not for accounting; exact amounts stay as NUMERIC in the database.
- **Per-process FX cache.** With several API workers each keeps its own cache; a shared cache
  (Redis) would be needed at scale.
- **Failed staging orders are not retried automatically.** They are reprocessed only when a new
  load for the same `order_number` arrives.
- **CORS defaults to `*`** for local development. Set `CORS_ORIGINS` in any real deployment.

## Project layout

```
sql/
  01_schema.sql            tables and indexes
  02_seed.sql              deterministic sample data
  03_metric_functions.sql  the 4 metric stored functions
  04_natural_keys.sql      sku / tax_id / order_number / line_number (migration)
  05_staging.sql           landing table for external loads
  06_reconciliation.sql    fn_reconcile_staging (idempotent upsert)
  07_staging_sample.sql    sample load (manual)
src/sales_analytics/
  db.py                    connection + stored-function calls
  metrics.py               stored functions -> DataFrames
  period.py                period parsing (shared by CLI and API)
  fx.py                    exchange rates: cache + stale fallback
  reports.py               `sales-report` CLI
  fx_demo.py               `fx-demo` CLI
  api/                     FastAPI app, dependencies, schemas, routers
tests/                     pytest suite
benchmarks/measure.py      produces the numbers in "Results"
docker/initdb.sh           applies sql/01..06 on the first database start
```

## Running without Docker

With Python 3.12, [uv](https://docs.astral.sh/uv/) and the `db` service running:

```bash
cp .env.example .env          # points to localhost:5433
uv sync
uv run uvicorn sales_analytics.api.main:app --reload
uv run sales-report --period last-30d
uv run pytest
```

## Testing and CI

`.github/workflows/ci.yml` runs `ruff check`, `ruff format --check` and `pytest` on Ubuntu
against a `postgres:16-alpine` service container. Locally: `docker compose run --rm api pytest`.

## License

[MIT](LICENSE)

## Contact

Need a SQL Server migration or data pipeline? Reach out on LinkedIn or Upwork.

- LinkedIn: https://www.linkedin.com/in/caique-milhomem-01476a196/
- Upwork: https://www.upwork.com/freelancers/~01fa5e251e5513107d
