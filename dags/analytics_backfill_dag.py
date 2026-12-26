"""Manual backfill DAG: full-refresh dbt models, then re-run tests.

Triggered by hand (no schedule) after a source fix or a model change
that needs history rebuilt. Same deployment notes as
``analytics_pipeline_dag.py``; imports are guarded for local checks.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.bash import BashOperator
    from airflow.operators.python import PythonOperator

    AIRFLOW_AVAILABLE = True
except ImportError:  # pragma: no cover
    AIRFLOW_AVAILABLE = False

try:
    from analytics_pipeline_dag import run_quality_checks  # same dags folder
except ImportError:  # local syntax checks without the dags folder on sys.path
    run_quality_checks = None  # type: ignore[assignment]

DBT_PROJECT_DIR = os.environ.get("DBT_PROJECT_DIR", "/opt/analytics-platform")

default_args = {
    "owner": "analytics",
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
    "depends_on_past": False,
}

if AIRFLOW_AVAILABLE:
    with DAG(
        dag_id="analytics_backfill",
        description="Manual full-refresh backfill of all dbt models",
        schedule=None,
        start_date=datetime(2026, 1, 1),
        catchup=False,
        default_args=default_args,
        tags=["analytics", "backfill", "dbt"],
    ) as dag:
        dbt_full_refresh = BashOperator(
            task_id="dbt_run_full_refresh",
            bash_command=(
                f"cd {DBT_PROJECT_DIR} && dbt run --full-refresh --profiles-dir ."
            ),
        )
        dbt_test = BashOperator(
            task_id="dbt_test",
            bash_command=f"cd {DBT_PROJECT_DIR} && dbt test --profiles-dir .",
        )
        quality = PythonOperator(
            task_id="data_quality_checks",
            python_callable=run_quality_checks,
        )

        dbt_full_refresh >> dbt_test >> quality
