"""DAG files and dbt project structure, checked without Airflow/dbt installed."""
import ast
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_dag_files_parse_and_import_without_airflow():
    for dag_file in sorted((ROOT / "dags").glob("*.py")):
        ast.parse(dag_file.read_text())  # syntax check
        module = _load_module(dag_file)  # guarded imports: must not raise
        assert hasattr(module, "AIRFLOW_AVAILABLE")


def test_main_dag_declares_schedule_retries_and_dependencies():
    source = (ROOT / "dags" / "analytics_pipeline_dag.py").read_text()
    assert 'schedule="0 6 * * *"' in source
    assert '"retries": 2' in source
    assert "ingest >> dbt_seed >> dbt_run >> dbt_test" in source
    assert "BashOperator" in source and "PythonOperator" in source
    assert "dbt run" in source and "dbt test" in source


def test_dbt_project_layout():
    assert (ROOT / "dbt_project.yml").exists()
    assert (ROOT / "profiles.yml.example").exists()
    for model in [
        "models/staging/stg_customers.sql", "models/staging/stg_orders.sql",
        "models/staging/stg_order_items.sql", "models/staging/stg_products.sql",
        "models/staging/stg_events.sql",
        "models/intermediate/int_order_items_enriched.sql",
        "models/intermediate/int_customer_orders.sql",
        "models/marts/dim_customers.sql", "models/marts/dim_products.sql",
        "models/marts/fct_orders.sql", "models/marts/fct_daily_revenue.sql",
    ]:
        assert (ROOT / model).exists(), model
    assert len(list((ROOT / "macros").glob("*.sql"))) >= 2
    assert len(list((ROOT / "seeds").glob("*.csv"))) >= 1


def test_dbt_models_use_ref_and_source():
    staging = (ROOT / "models/staging/stg_orders.sql").read_text()
    assert "source('raw', 'raw_orders')" in staging
    mart = (ROOT / "models/marts/fct_orders.sql").read_text()
    assert "ref('stg_orders')" in mart
    assert "ref('int_order_items_enriched')" in mart


def test_dbt_schema_tests_declared():
    staging_yml = (ROOT / "models/staging/_staging__models.yml").read_text()
    marts_yml = (ROOT / "models/marts/_marts__models.yml").read_text()
    for text in (staging_yml, marts_yml):
        assert "unique" in text and "not_null" in text
        assert "relationships" in text and "accepted_values" in text
