"""Data quality checks engine — the local mirror of ``dbt test``.

Check types: uniqueness, not-null, referential integrity, accepted
values, freshness (raw data landed recently) and row-count anomaly
(a mart shrinking sharply versus the previous pipeline run).
Every result is persisted to ``quality_check_results`` and failing
checks are flagged with the number of offending rows.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import table_exists
from app.repositories import utcnow_iso
from app.schemas import EVENT_TYPES, ORDER_STATUSES

# (check_name, table, sql returning the count of failing rows)
_SQL_CHECKS: list[tuple[str, str, str]] = [
    ("unique_dim_customers_customer_id", "dim_customers",
     "SELECT COUNT(*) FROM (SELECT customer_id FROM dim_customers"
     " GROUP BY customer_id HAVING COUNT(*) > 1)"),
    ("unique_dim_products_product_id", "dim_products",
     "SELECT COUNT(*) FROM (SELECT product_id FROM dim_products"
     " GROUP BY product_id HAVING COUNT(*) > 1)"),
    ("unique_fct_orders_order_id", "fct_orders",
     "SELECT COUNT(*) FROM (SELECT order_id FROM fct_orders"
     " GROUP BY order_id HAVING COUNT(*) > 1)"),
    ("unique_stg_orders_order_id", "stg_orders",
     "SELECT COUNT(*) FROM (SELECT order_id FROM stg_orders"
     " GROUP BY order_id HAVING COUNT(*) > 1)"),
    ("not_null_dim_customers_email", "dim_customers",
     "SELECT COUNT(*) FROM dim_customers WHERE email IS NULL OR email = ''"),
    ("not_null_fct_orders_customer_id", "fct_orders",
     "SELECT COUNT(*) FROM fct_orders WHERE customer_id IS NULL OR customer_id = ''"),
    ("not_null_fct_orders_order_date", "fct_orders",
     "SELECT COUNT(*) FROM fct_orders WHERE order_date IS NULL"),
    ("relationships_fct_orders_customer_id", "fct_orders",
     "SELECT COUNT(*) FROM fct_orders f LEFT JOIN dim_customers d"
     " ON d.customer_id = f.customer_id WHERE d.customer_id IS NULL"),
    ("relationships_int_items_product_id", "int_order_items_enriched",
     "SELECT COUNT(*) FROM int_order_items_enriched e LEFT JOIN dim_products p"
     " ON p.product_id = e.product_id WHERE p.product_id IS NULL"),
    ("accepted_values_fct_orders_status", "fct_orders",
     "SELECT COUNT(*) FROM fct_orders WHERE status NOT IN ("
     + ", ".join(f"'{s}'" for s in ORDER_STATUSES) + ")"),
    ("accepted_values_stg_events_event_type", "stg_events",
     "SELECT COUNT(*) FROM stg_events WHERE event_type NOT IN ("
     + ", ".join(f"'{s}'" for s in EVENT_TYPES) + ")"),
    ("non_negative_fct_orders_net_revenue", "fct_orders",
     "SELECT COUNT(*) FROM fct_orders WHERE net_revenue_cents < 0"),
]


def _result(name: str, table: str, failed: int, details: str) -> dict[str, Any]:
    return {
        "check_name": name,
        "table_name": table,
        "status": "pass" if failed == 0 else "fail",
        "failed_rows": failed,
        "details": details,
    }


def _freshness_check(
    conn: sqlite3.Connection, threshold_hours: float, now: datetime | None
) -> dict[str, Any]:
    row = conn.execute("SELECT MAX(loaded_at) FROM raw_orders").fetchone()
    latest = row[0] if row else None
    if not latest:
        return _result("freshness_raw_orders", "raw_orders", 1, "no raw orders loaded")
    loaded = datetime.fromisoformat(latest)
    if loaded.tzinfo is None:
        loaded = loaded.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    age_hours = (current - loaded).total_seconds() / 3600
    failed = 0 if age_hours <= threshold_hours else 1
    return _result(
        "freshness_raw_orders", "raw_orders", failed,
        f"latest loaded_at {latest}, age {age_hours:.2f}h, threshold {threshold_hours}h",
    )


def _row_count_anomaly_check(
    conn: sqlite3.Connection, run_id: int | None, drop_threshold: float
) -> dict[str, Any]:
    current = 0
    if table_exists(conn, "fct_orders"):
        current = int(conn.execute("SELECT COUNT(*) FROM fct_orders").fetchone()[0])
    # Previous completed model run for fct_orders from an earlier pipeline run.
    if run_id is None:
        row = conn.execute(
            "SELECT rows_affected FROM model_runs WHERE model_name = 'fct_orders'"
            " AND status = 'success' ORDER BY model_run_id DESC LIMIT 1 OFFSET 1"
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT rows_affected FROM model_runs WHERE model_name = 'fct_orders'"
            " AND status = 'success' AND (run_id IS NULL OR run_id < ?)"
            " ORDER BY model_run_id DESC LIMIT 1",
            (run_id,),
        ).fetchone()
    if row is None:
        return _result(
            "row_count_anomaly_fct_orders", "fct_orders", 0,
            f"no previous run to compare; current rows {current}",
        )
    previous = int(row[0])
    if previous > 0 and current < previous * (1 - drop_threshold):
        return _result(
            "row_count_anomaly_fct_orders", "fct_orders", previous - current,
            f"rows dropped {previous} -> {current} (>{drop_threshold:.0%} drop)",
        )
    return _result(
        "row_count_anomaly_fct_orders", "fct_orders", 0,
        f"rows {previous} -> {current}, within {drop_threshold:.0%} drop threshold",
    )


def run_quality_checks(
    conn: sqlite3.Connection,
    run_id: int | None = None,
    freshness_threshold_hours: float = 48.0,
    drop_threshold: float = 0.5,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for name, table, sql in _SQL_CHECKS:
        if not table_exists(conn, table):
            results.append(_result(name, table, 1, f"table {table} does not exist yet"))
            continue
        failed = int(conn.execute(sql).fetchone()[0])
        results.append(_result(name, table, failed, "ok" if failed == 0 else f"{failed} failing row(s)"))
    results.append(_freshness_check(conn, freshness_threshold_hours, now))
    results.append(_row_count_anomaly_check(conn, run_id, drop_threshold))

    checked_at = utcnow_iso()
    conn.executemany(
        "INSERT INTO quality_check_results"
        " (run_id, check_name, table_name, status, failed_rows, details, checked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (run_id, r["check_name"], r["table_name"], r["status"],
             r["failed_rows"], r["details"], checked_at)
            for r in results
        ],
    )
    conn.commit()
    for result in results:
        result["run_id"] = run_id
        result["checked_at"] = checked_at
    return results


def quality_results(
    conn: sqlite3.Connection, run_id: int | None = None, limit: int = 200
) -> list[dict[str, Any]]:
    if run_id is None:
        rows = conn.execute(
            "SELECT * FROM quality_check_results ORDER BY result_id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM quality_check_results WHERE run_id = ? ORDER BY result_id",
            (run_id,),
        ).fetchall()
    return [dict(row) for row in rows]
