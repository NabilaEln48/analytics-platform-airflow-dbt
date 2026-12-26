# Analytics Platform — Airflow + dbt ELT

An e-commerce analytics platform built the way a small data team would
build it: raw records land with lineage, dbt-style models clean and
aggregate them in layers (staging → intermediate → marts), data quality
checks guard every run, and an API serves the marts. An Airflow DAG
orchestrates the daily run in deployment.

**Honest stack notes.** Locally this runs on Python 3.12, FastAPI and
stdlib SQLite — no Airflow or dbt install needed. A local transformation
runner executes SQL that mirrors the dbt models (same names, columns and
business rules) so the whole pipeline genuinely runs in dev and CI. The
dbt project (`dbt_project.yml`, `models/`, `macros/`, `seeds/`) and the
Airflow DAGs (`dags/`) are the deployment artefacts for a real warehouse
and scheduler; they are not executed by the local app, and the DAG files
guard their Airflow imports so they can be syntax-checked without it.
Seed data is clearly labelled sample data (`source = "seed-sample-data"`);
every number below comes from those rows, nothing else.

## Architecture

```
 sources / API clients
        │  POST /ingest/{customers,products,orders,order-items,events}
        ▼
 ┌─────────────┐   per-record validation, bad rows rejected,
 │  raw_*      │   batch survives; source + loaded_at lineage
 └──────┬──────┘
        ▼
 ┌─────────────┐   stg_*   cleaned, de-duplicated (latest per key)
 │  staging    │
 └──────┬──────┘
        ▼
 ┌─────────────┐   int_*   order items enriched, customer order history
 │ intermediate│
 └──────┬──────┘
        ▼
 ┌─────────────┐   dim_customers (RFM + segment), dim_products,
 │  marts      │   fct_orders, fct_daily_revenue
 └──────┬──────┘
        ├──► data quality checks (unique / not-null / relationships /
        │    accepted values / freshness / row-count anomaly)
        └──► analytics API (revenue, top products, segments,
             funnel, cohort retention)

 Orchestration:  local  POST /pipeline/runs  (seed → transform → quality)
                 deploy Airflow DAG analytics_pipeline (daily 06:00):
                        ingest >> dbt seed >> dbt run >> dbt test
                               >> dbt source freshness >> quality checks
```

Revenue rule, applied everywhere: only `paid`, `shipped` and `delivered`
orders count as revenue. Amounts are integer cents.

## Run locally

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then run the full pipeline on the sample data and query the marts:

```bash
curl -X POST localhost:8000/pipeline/runs -H 'Content-Type: application/json' \
     -d '{"seed": true}'
curl localhost:8000/analytics/overview
curl "localhost:8000/analytics/revenue?granularity=month"
curl localhost:8000/analytics/top-products
curl localhost:8000/analytics/funnel
curl localhost:8000/analytics/cohort-retention
```

With the sample data, overview reports `total_revenue_cents: 35500`
across 5 revenue orders and 6 customers.

Docker:

```bash
docker compose up --build        # API on :8000, SQLite in a named volume
docker compose --profile warehouse up   # + Postgres for the dbt project
```

Tests:

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## API reference

| Method & path | Purpose |
|---|---|
| `GET /health` | Liveness + version |
| `POST /ingest/{entity}` | Batch-ingest raw records (`customers`, `products`, `orders`, `order-items`, `events`). Body: `{"source": "...", "records": [...]}`. Returns `accepted`, `rejected` and per-record `errors` (index + field messages). |
| `POST /ingest/seed` | Load the labelled sample data through the ingestion path |
| `GET /ingest/stats` | Raw table row counts |
| `POST /pipeline/runs` | Trigger a run: optional seed → transform all models → quality checks. `201` with per-model and per-check detail |
| `GET /pipeline/runs` | List runs, newest first |
| `GET /pipeline/runs/{id}` | Run detail with model runs and quality results |
| `POST /pipeline/transform` | Rebuild staging/intermediate/marts only |
| `POST /quality/run` | Run all 14 quality checks now, persist results |
| `GET /quality/results` | Recent quality check results |
| `GET /analytics/overview` | Total revenue, orders, customers, AOV |
| `GET /analytics/revenue?granularity=day\|month` | Revenue time series |
| `GET /analytics/top-products?limit=10` | Products by recognised revenue |
| `GET /analytics/customer-segments` | Segment counts + per-customer RFM |
| `GET /analytics/funnel` | Distinct sessions per funnel step + conversion |
| `GET /analytics/cohort-retention` | Cohorts by first-order month, retention by month offset |

Example batch ingest (one bad record does not sink the batch):

```bash
curl -X POST localhost:8000/ingest/customers -H 'Content-Type: application/json' -d '{
  "source": "crm-export",
  "records": [
    {"customer_id": "cust-100", "email": "sam@example.com",
     "full_name": "Sam Example", "country": "CA", "signup_date": "2026-03-10"},
    {"customer_id": "cust-101", "email": "not-an-email",
     "full_name": "Bad Row", "country": "CA", "signup_date": "2026-03-10"}
  ]}'
# {"entity":"customers","accepted":1,"rejected":1,
#  "errors":[{"index":1,"errors":[{"field":"email","message":"..."}]}]}
```

## dbt project (deployment)

```bash
cp profiles.yml.example profiles.yml   # fill in warehouse credentials
dbt seed && dbt run && dbt test && dbt source freshness
```

Models use `source('raw', ...)` for the landed tables and `ref()` between
layers; schema YAML declares `unique`, `not_null`, `relationships` and
`accepted_values` tests; macros cover cents→dollars conversion, the
revenue-status list, and latest-record de-duplication. The local runner
in `app/models_sql.py` mirrors these models for SQLite — keep the two in
step when changing business rules.

## Airflow DAGs (deployment)

- `dags/analytics_pipeline_dag.py` — daily 06:00, 2 retries:
  ingest → dbt seed → dbt run → dbt test → source freshness → quality.
- `dags/analytics_backfill_dag.py` — manual full-refresh backfill.

Airflow is deliberately not a local dependency; CI syntax-checks the DAG
files with `compileall` and the test suite verifies their structure.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ANALYTICS_DB_PATH` | `data/analytics.db` | SQLite database file |
| `ANALYTICS_FRESHNESS_HOURS` | `48` | Freshness check threshold for raw orders |

## Project layout

```
app/
  main.py            FastAPI factory + /health
  config.py  db.py   settings; SQLite schema (raw, runs, quality)
  schemas.py         pydantic record + request schemas
  repositories.py    raw inserts with lineage, counts
  seed_data.py       labelled deterministic sample data
  models_sql.py      local SQL mirroring the dbt models
  services/          ingestion, seed, transformations, quality,
                     analytics, pipeline orchestration
  routes/            ingestion, analytics, pipeline/quality endpoints
models/              dbt staging / intermediate / marts + schema tests
macros/  seeds/      dbt macros and reference-data seeds
dags/                Airflow DAGs (deployment)
tests/               pytest suite (ingestion, transforms, quality,
                     analytics, pipeline, DAG/dbt structure)
Dockerfile  docker-compose.yml  .github/workflows/ci.yml
```

## Limitations

- SQLite locally, single connection: right for dev/CI and demos, not a
  concurrent production warehouse. The dbt project targets Postgres.
- The local runner rebuilds model tables each run (full refresh); there
  is no incremental model logic yet.
- Customer segments are simple RFM thresholds, not a statistical model.
- Currency is carried on orders but revenue is summed as-is; the sample
  data's revenue orders are all CAD. Multi-currency conversion is out of
  scope.

Made by ELN
