"""Transformations: staging dedupe/cleaning, intermediate, marts."""
from app.services.seed import load_seed
from app.services.transformations import run_transformations


def _built(conn):
    load_seed(conn)
    results = run_transformations(conn)
    assert all(r["status"] == "success" for r in results)
    return results


def test_all_eleven_models_run_in_layer_order(conn):
    results = _built(conn)
    assert [r["model_name"] for r in results] == [
        "stg_customers", "stg_products", "stg_orders", "stg_order_items", "stg_events",
        "int_order_items_enriched", "int_customer_orders",
        "dim_customers", "dim_products", "fct_orders", "fct_daily_revenue",
    ]
    assert [r["layer"] for r in results] == (
        ["staging"] * 5 + ["intermediate"] * 2 + ["marts"] * 4
    )


def test_model_runs_recorded_with_rows_and_duration(conn):
    _built(conn)
    rows = conn.execute(
        "SELECT model_name, rows_affected, duration_ms, status FROM model_runs"
    ).fetchall()
    assert len(rows) == 11
    by_name = {r["model_name"]: r for r in rows}
    assert by_name["fct_orders"]["rows_affected"] == 8
    assert by_name["dim_customers"]["rows_affected"] == 6
    assert all(r["duration_ms"] >= 0 and r["status"] == "success" for r in rows)


def test_staging_dedupes_latest_record_wins(conn):
    load_seed(conn)
    # Same customer re-ingested with a new email: staging keeps the latest.
    from app.services.ingestion import ingest_batch
    ingest_batch(conn, "customers", [
        {"customer_id": "cust-001", "email": "ada.new@example.com",
         "full_name": "Ada Sample", "country": "CA", "signup_date": "2025-11-02"},
    ], source="crm-update")
    run_transformations(conn)
    rows = conn.execute(
        "SELECT email FROM stg_customers WHERE customer_id = 'cust-001'"
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["email"] == "ada.new@example.com"


def test_reseeding_does_not_duplicate_marts(conn):
    _built(conn)
    load_seed(conn)
    run_transformations(conn)
    assert conn.execute("SELECT COUNT(*) FROM dim_customers").fetchone()[0] == 6
    assert conn.execute("SELECT COUNT(*) FROM fct_orders").fetchone()[0] == 8


def test_fct_orders_net_revenue_and_status_flags(conn):
    _built(conn)
    rows = {r["order_id"]: r for r in conn.execute("SELECT * FROM fct_orders")}
    assert rows["ord-001"]["net_revenue_cents"] == 12000  # 2*5000-1000 + 3000
    assert rows["ord-001"]["is_revenue"] == 1
    assert rows["ord-004"]["is_revenue"] == 0  # cancelled
    assert rows["ord-006"]["is_revenue"] == 0  # placed, not yet paid
    assert rows["ord-008"]["is_revenue"] == 0  # refunded
    assert rows["ord-007"]["net_revenue_cents"] == 5500


def test_dim_customers_segments_and_rfm(conn):
    _built(conn)
    rows = {r["customer_id"]: r for r in conn.execute("SELECT * FROM dim_customers")}
    assert rows["cust-001"]["segment"] == "champion"
    assert rows["cust-001"]["frequency"] == 2
    assert rows["cust-001"]["monetary_cents"] == 17000
    assert rows["cust-001"]["recency_days"] == 24
    assert rows["cust-001"]["is_returning"] == 1
    assert rows["cust-002"]["segment"] == "loyal"
    assert rows["cust-005"]["segment"] == "new"
    assert rows["cust-003"]["segment"] == "no_purchase"
    assert rows["cust-003"]["recency_days"] is None


def test_dim_products_revenue_excludes_non_revenue_orders(conn):
    _built(conn)
    rows = {r["product_id"]: r for r in conn.execute("SELECT * FROM dim_products")}
    assert rows["prod-001"]["revenue_cents"] == 14000
    assert rows["prod-001"]["units_sold"] == 3
    assert rows["prod-004"]["revenue_cents"] == 0  # only in a cancelled order
    assert rows["prod-005"]["units_sold"] == 4  # placed order not counted


def test_fct_daily_revenue(conn):
    _built(conn)
    rows = {r["order_date"]: r for r in conn.execute("SELECT * FROM fct_daily_revenue")}
    assert rows["2026-01-05"]["revenue_cents"] == 12000
    assert "2026-01-15" not in rows  # cancelled order day has no revenue row
    assert sum(r["revenue_cents"] for r in rows.values()) == 35500


def test_intermediate_line_math(conn):
    _built(conn)
    row = conn.execute(
        "SELECT * FROM int_order_items_enriched WHERE order_item_id = 'item-001'"
    ).fetchone()
    assert row["line_gross_cents"] == 10000
    assert row["line_net_cents"] == 9000
    assert row["product_category"] == "electronics"
