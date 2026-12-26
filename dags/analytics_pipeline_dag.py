"""Daily ELT DAG: ingest -> dbt run -> dbt test -> quality checks.

Deployment artefact: this runs on an Airflow scheduler with dbt
installed and a warehouse profile configured (see
``profiles.yml.example``). It is intentionally NOT part of the local
runtime — locally, ``POST /pipeline/runs`` executes the same steps
against SQLite. Imports are guarded so the file can be syntax-checked
(and unit-tested for structure) where Airflow is not installed.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.bash import BashOperator
    from airflow.operators.python import PythonOperator

    AIRFLOW_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without Airflow
    AIRFLOW_AVAILABLE = False

DBT_PROJECT_DIR = os.environ.get("DBT_PROJECT_DIR", "/opt/analytics-platform")
ANALYTICS_API_URL = os.environ.get("ANALYTICS_API_URL", "http://localhost:8000")

default_args = {
    "owner": "analytics",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "depends_on_past": False,
}


def trigger_ingest(**context) -> dict:
    """Ask the ingestion API to load the latest source extract.

    In deployment the extract lands in the raw schema first; this call
    records the load and returns accepted/rejected counts for the log.
    """
    request = urllib.request.Request(
        f"{ANALYTICS_API_URL}/ingest/seed",
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.loads(response.read())
    context["ti"].xcom_push(key="ingest_result", value=result)
    return result


def run_quality_checks(**context) -> dict:
    """Run the platform quality checks and fail the task if any fail."""
    request = urllib.request.Request(
        f"{ANALYTICS_API_URL}/quality/run",
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.loads(response.read())
    if result["failed"]:
        raise RuntimeError(f"{result['failed']} data quality check(s) failed")
    return result


if AIRFLOW_AVAILABLE:
    with DAG(
        dag_id="analytics_pipeline",
        description="Daily e-commerce ELT: ingest, dbt models, dbt tests, quality checks",
        schedule="0 6 * * *",
        start_date=datetime(2026, 1, 1),
        catchup=False,
        default_args=default_args,
        tags=["analytics", "elt", "dbt"],
    ) as dag:
        ingest = PythonOperator(
            task_id="ingest_raw_records",
            python_callable=trigger_ingest,
        )
        dbt_seed = BashOperator(
            task_id="dbt_seed",
            bash_command=f"cd {DBT_PROJECT_DIR} && dbt seed --profiles-dir .",
        )
        dbt_run = BashOperator(
            task_id="dbt_run",
            bash_command=f"cd {DBT_PROJECT_DIR} && dbt run --profiles-dir .",
        )
        dbt_test = BashOperator(
            task_id="dbt_test",
            bash_command=f"cd {DBT_PROJECT_DIR} && dbt test --profiles-dir .",
        )
        dbt_freshness = BashOperator(
            task_id="dbt_source_freshness",
            bash_command=f"cd {DBT_PROJECT_DIR} && dbt source freshness --profiles-dir .",
        )
        quality = PythonOperator(
            task_id="data_quality_checks",
            python_callable=run_quality_checks,
        )

        ingest >> dbt_seed >> dbt_run >> dbt_test >> dbt_freshness >> quality
