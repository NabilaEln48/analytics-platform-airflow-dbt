"""SQLite storage layer.

The warehouse is modelled in layers, mirroring a dbt project:

* ``raw_*``   -- landed records exactly as ingested, plus lineage
  (``source`` and ``loaded_at`` on every row).
* ``stg_*``   -- cleaned, de-duplicated staging models.
* ``int_*``   -- intermediate joins / enrichments.
* ``dim_*`` / ``fct_*`` -- marts the analytics API reads from.

Pipeline bookkeeping (``pipeline_runs``, ``model_runs``,
``quality_check_results``) lives alongside the warehouse tables.
Only the stdlib ``sqlite3`` driver is used locally; the dbt project in
this repo targets a real warehouse (see ``profiles.yml.example``).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

RAW_TABLES = ("raw_customers", "raw_products", "raw_orders", "raw_order_items", "raw_events")
STAGING_TABLES = ("stg_customers", "stg_products", "stg_orders", "stg_order_items", "stg_events")
INTERMEDIATE_TABLES = ("int_order_items_enriched", "int_customer_orders")
MART_TABLES = ("dim_customers", "dim_products", "fct_orders", "fct_daily_revenue")

# Statuses that count as recognised revenue everywhere in the platform.
REVENUE_STATUSES = ("paid", "shipped", "delivered")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_customers (
    customer_id TEXT NOT NULL,
    email TEXT NOT NULL,
    full_name TEXT NOT NULL,
    country TEXT NOT NULL,
    signup_date TEXT NOT NULL,
    source TEXT NOT NULL,
    loaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_products (
    product_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    source TEXT NOT NULL,
    loaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_orders (
    order_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    ordered_at TEXT NOT NULL,
    status TEXT NOT NULL,
    currency TEXT NOT NULL,
    channel TEXT NOT NULL,
    source TEXT NOT NULL,
    loaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_order_items (
    order_item_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    discount_cents INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL,
    loaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_events (
    event_id TEXT NOT NULL,
    customer_id TEXT,
    session_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    product_id TEXT,
    occurred_at TEXT NOT NULL,
    source TEXT NOT NULL,
    loaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    records_ingested INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    models_succeeded INTEGER NOT NULL DEFAULT 0,
    models_failed INTEGER NOT NULL DEFAULT 0,
    checks_passed INTEGER NOT NULL DEFAULT 0,
    checks_failed INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
CREATE TABLE IF NOT EXISTS model_runs (
    model_run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    model_name TEXT NOT NULL,
    layer TEXT NOT NULL,
    status TEXT NOT NULL,
    rows_affected INTEGER NOT NULL DEFAULT 0,
    duration_ms REAL NOT NULL DEFAULT 0,
    error TEXT,
    executed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quality_check_results (
    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    check_name TEXT NOT NULL,
    table_name TEXT NOT NULL,
    status TEXT NOT NULL,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    details TEXT NOT NULL DEFAULT '',
    checked_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_model_runs_run ON model_runs(run_id);
CREATE INDEX IF NOT EXISTS idx_quality_run ON quality_check_results(run_id);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.commit()


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = ?",
        (table,),
    ).fetchone()
    return row is not None


def row_count(conn: sqlite3.Connection, table: str) -> int:
    if not table_exists(conn, table):
        return 0
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
