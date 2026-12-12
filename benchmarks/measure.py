"""Measure the numbers published in the README "Results" section.

Run against the docker compose stack (API + seeded database):

    docker compose exec api python benchmarks/measure.py

It reports dataset size, per-route HTTP latency (sequential requests with a keep-alive
client, after a warm-up), the time of a full `sales-report` run and the reconciliation
results on a scratch database. Output: stdout + data/benchmarks/results.md.
"""

from __future__ import annotations

import argparse
import os
import platform
import statistics
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import psycopg2
from psycopg2.extensions import make_dsn

ROOT = Path(__file__).resolve().parents[1]
ROUTES = [
    "/",
    "/sales/summary?period=last-365d",
    "/sales/top-products?period=last-365d&limit=10",
    "/sales/by-category?period=last-365d",
    "/customers/top?period=last-365d&limit=10",
    "/sales/summary/fx?period=last-365d&currency=USD",
]


def dataset_counts(dsn: str) -> dict[str, int]:
    sql = {
        "customers": "SELECT COUNT(*) FROM customers",
        "products": "SELECT COUNT(*) FROM products",
        "orders": "SELECT COUNT(*) FROM orders",
        "completed orders": "SELECT COUNT(*) FROM orders WHERE status = 'completed'",
        "order items": "SELECT COUNT(*) FROM order_items",
    }
    with psycopg2.connect(dsn) as conn, conn.cursor() as cur:
        out = {}
        for name, query in sql.items():
            cur.execute(query)
            out[name] = cur.fetchone()[0]
    return out


def route_latency(base_url: str, n: int, warmup: int) -> list[dict]:
    results = []
    with httpx.Client(base_url=base_url, timeout=30) as client:
        for route in ROUTES:
            for _ in range(warmup):
                client.get(route).raise_for_status()
            samples = []
            for _ in range(n):
                start = time.perf_counter()
                client.get(route).raise_for_status()
                samples.append((time.perf_counter() - start) * 1000)
            samples.sort()
            results.append(
                {
                    "route": route,
                    "p50": statistics.median(samples),
                    "p95": samples[int(0.95 * (len(samples) - 1))],
                    "mean": statistics.fmean(samples),
                }
            )
    return results


def report_run_seconds() -> tuple[float, int]:
    from sales_analytics.reports import build_parser, run

    with tempfile.TemporaryDirectory() as tmp:
        args = build_parser().parse_args(["--period", "last-365d", "--output", tmp])
        start = time.perf_counter()
        code = run(args)
        elapsed = time.perf_counter() - start
        files = len(list(Path(tmp).iterdir()))
    if code != 0:
        raise SystemExit(f"sales-report failed with exit code {code}")
    return elapsed, files


def reconciliation(dsn: str) -> list[tuple[str, tuple, float]]:
    """Apply sql/01..06 to a scratch database and run the sample load 3 times."""
    name = "sales_analytics_benchmark"
    admin = psycopg2.connect(make_dsn(dsn, dbname="postgres"))
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        cur.execute(f'CREATE DATABASE "{name}"')

    sample = (ROOT / "sql" / "07_staging_sample.sql").read_text(encoding="utf-8")
    conn = psycopg2.connect(make_dsn(dsn, dbname=name))
    conn.autocommit = True
    steps = []
    try:
        with conn.cursor() as cur:
            for path in sorted((ROOT / "sql").glob("0[1-6]_*.sql")):
                cur.execute(path.read_text(encoding="utf-8"))
            for label, reload in (
                ("first load", True),
                ("same load again", True),
                ("re-run, nothing new", False),
            ):
                if reload:
                    cur.execute(sample)
                start = time.perf_counter()
                cur.execute("SELECT inserted, updated, skipped, errors FROM fn_reconcile_staging()")
                row = cur.fetchone()
                steps.append((label, row, (time.perf_counter() - start) * 1000))
    finally:
        conn.close()
        with admin.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.close()
    return steps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("-n", type=int, default=200, help="requests per route")
    parser.add_argument("--warmup", type=int, default=10)
    args = parser.parse_args()

    dsn = os.environ["DATABASE_URL"]
    counts = dataset_counts(dsn)
    latency = route_latency(args.base_url, args.n, args.warmup)
    report_seconds, report_files = report_run_seconds()
    recon = reconciliation(dsn)

    lines = [
        "# Benchmark results",
        "",
        f"- Measured at: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        f"- Python {platform.python_version()} on {platform.machine()} ({os.cpu_count()} CPUs)",
        f"- {args.n} sequential requests per route after {args.warmup} warm-up requests",
        "",
        "## Dataset",
        "",
        "| Table | Rows |",
        "|---|---|",
        *[f"| {k} | {v:,} |" for k, v in counts.items()],
        "",
        "## API latency (ms)",
        "",
        "| Route | p50 | p95 | mean |",
        "|---|---|---|---|",
        *[
            f"| `{r['route']}` | {r['p50']:.1f} | {r['p95']:.1f} | {r['mean']:.1f} |"
            for r in latency
        ],
        "",
        "The FX route serves the exchange rate from the in-memory cache after the first call.",
        "",
        "## Batch report",
        "",
        f"`sales-report --period last-365d`: {report_seconds:.2f} s, {report_files} files written.",
        "",
        "## Reconciliation (sql/07 sample load)",
        "",
        "| Step | inserted | updated | skipped | errors | ms |",
        "|---|---|---|---|---|---|",
        *[f"| {label} | {' | '.join(map(str, row))} | {ms:.1f} |" for label, row, ms in recon],
        "",
    ]
    text = "\n".join(lines)
    out = ROOT / "data" / "benchmarks" / "results.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
