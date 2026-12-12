# Benchmark results

- Measured at: 2026-12-12 01:40 UTC
- Python 3.12.16 on x86_64 (8 CPUs)
- 200 sequential requests per route after 10 warm-up requests

## Dataset

| Table | Rows |
|---|---|
| customers | 300 |
| products | 40 |
| orders | 4,000 |
| completed orders | 3,702 |
| order items | 10,118 |

## API latency (ms)

| Route | p50 | p95 | mean |
|---|---|---|---|
| `/` | 1.6 | 3.4 | 1.8 |
| `/sales/summary?period=last-365d` | 26.4 | 48.7 | 29.8 |
| `/sales/top-products?period=last-365d&limit=10` | 40.1 | 75.8 | 43.1 |
| `/sales/by-category?period=last-365d` | 34.4 | 63.3 | 38.5 |
| `/customers/top?period=last-365d&limit=10` | 34.6 | 87.2 | 41.3 |
| `/sales/summary/fx?period=last-365d&currency=USD` | 33.4 | 55.9 | 36.0 |

The FX route serves the exchange rate from the in-memory cache after the first call.

## Batch report

`sales-report --period last-365d`: 0.15 s, 9 files written.

## Reconciliation (sql/07 sample load)

| Step | inserted | updated | skipped | errors | ms |
|---|---|---|---|---|---|
| first load | 2 | 0 | 0 | 1 | 12.4 |
| same load again | 0 | 2 | 0 | 1 | 6.0 |
| re-run, nothing new | 0 | 0 | 2 | 0 | 0.9 |
