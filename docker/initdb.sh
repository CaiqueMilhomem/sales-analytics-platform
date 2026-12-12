#!/bin/sh
# Runs once, when the Postgres volume is empty: schema, seed, metric functions,
# natural keys, staging table and reconciliation function, in order.
set -e

for f in /sql/0[1-6]_*.sql; do
  echo "initdb: applying $f"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -q -f "$f"
done
