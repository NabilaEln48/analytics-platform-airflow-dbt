"""Data quality engine: pass on clean data, fail loudly on bad data."""
from datetime import datetime, timedelta, timezone

from app.services.quality import run_quality_checks
from app.services.seed import load_seed
from app.services.transformations import run_transformations


def _built(conn):
    load_seed(conn)
    run_transformations(conn)


def _by_name(results):
    return {r["check_name"]: r for r in results}


def test_all_checks_pass_on_seed_data(conn):
    _built(conn)
    results = run_quality_checks(conn)
    assert len(results) == 14
    assert all(r["status"] == "pass" for r in results), results


def test_results_persisted(conn):
    _built(conn)
    run_quality_checks(conn)
    count = conn.execute("SELECT COUNT(*) FROM quality_check_results").fetchone()[0]
    assert count == 14


def test_referential_integrity_failure_flagged(conn):
    _built(conn)
    conn.execute(
        "INSERT INTO fct_orders (order_id, customer_id, status, is_revenue,"
        " net_revenue_cents) VALUES ('ord-ghost', 'cust-ghost', 'paid', 1, 100)"
    )
    conn.commit()
    checks = _by_name(run_quality_checks(conn))
    assert checks["relationships_fct_orders_customer_id"]["status"] == "fail"
    assert checks["relationships_fct_orders_customer_id"]["failed_rows"] == 1


def test_uniqueness_failure_flagged(conn):
    _built(conn)
    conn.execute(
        "INSERT INTO dim_customers (customer_id, email) VALUES ('cust-001', 'dup@example.com')"
    )
    conn.commit()
    checks = _by_name(run_quality_checks(conn))
    assert checks["unique_dim_customers_customer_id"]["status"] == "fail"


def test_accepted_values_failure_flagged(conn):
    _built(conn)
    conn.execute("UPDATE fct_orders SET status = 'teleported' WHERE order_id = 'ord-001'")
    conn.commit()
    checks = _by_name(run_quality_checks(conn))
    assert checks["accepted_values_fct_orders_status"]["status"] == "fail"
    assert checks["accepted_values_fct_orders_status"]["failed_rows"] == 1


def test_not_null_failure_flagged(conn):
    _built(conn)
    conn.execute("UPDATE dim_customers SET email = '' WHERE customer_id = 'cust-002'")
    conn.commit()
    checks = _by_name(run_quality_checks(conn))
    assert checks["not_null_dim_customers_email"]["status"] == "fail"


def test_freshness_failure_when_data_is_stale(conn):
    _built(conn)
    future = datetime.now(timezone.utc) + timedelta(hours=100)
    checks = _by_name(run_quality_checks(conn, freshness_threshold_hours=48, now=future))
    assert checks["freshness_raw_orders"]["status"] == "fail"


def test_freshness_failure_when_nothing_loaded(conn):
    run_transformations(conn)
    checks = _by_name(run_quality_checks(conn))
    assert checks["freshness_raw_orders"]["status"] == "fail"


def test_row_count_anomaly_on_sharp_drop(conn, settings):
    from app.services.pipeline import run_pipeline
    run_pipeline(conn, settings, seed=True)
    # Simulate a bad second load: wipe raw orders, rebuild, compare.
    conn.execute("DELETE FROM raw_orders")
    conn.execute("DELETE FROM raw_order_items")
    conn.commit()
    run = run_pipeline(conn, settings, seed=False)
    anomaly = [c for c in run["quality_checks"]
               if c["check_name"] == "row_count_anomaly_fct_orders"][0]
    assert anomaly["status"] == "fail"
    assert run["status"] == "success_with_warnings"
    assert run["checks_failed"] >= 1


def test_quality_api_endpoints(seeded_client):
    response = seeded_client.post("/quality/run")
    body = response.json()
    assert body["passed"] == 14 and body["failed"] == 0
    results = seeded_client.get("/quality/results").json()["results"]
    assert len(results) >= 14
