"""Local transformation runner.

Executes every model in dependency order (staging -> intermediate ->
marts) against SQLite, rebuilding each model table, and records a
``model_runs`` row per model with rows affected, duration and status.
This mirrors ``dbt run`` for local dev/CI; see ``app/models_sql.py``.
"""
from __future__ import annotations

import sqlite3
import time
from typing import Any

from app.models_sql import ALL_MODELS
from app.repositories import utcnow_iso


def run_transformations(
    conn: sqlite3.Connection, run_id: int | None = None
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for model_name, layer, sql in ALL_MODELS:
        started = time.perf_counter()
        status, rows, error = "success", 0, None
        try:
            conn.execute(f"DROP TABLE IF EXISTS {model_name}")
            conn.execute(f"CREATE TABLE {model_name} AS {sql}")
            rows = int(conn.execute(f"SELECT COUNT(*) FROM {model_name}").fetchone()[0])
            conn.commit()
        except Exception as exc:  # recorded, then surfaced to the caller
            conn.rollback()
            status, error = "failed", str(exc)
        duration_ms = round((time.perf_counter() - started) * 1000, 3)
        conn.execute(
            "INSERT INTO model_runs (run_id, model_name, layer, status, rows_affected,"
            " duration_ms, error, executed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, model_name, layer, status, rows, duration_ms, error, utcnow_iso()),
        )
        conn.commit()
        results.append(
            {
                "model_name": model_name,
                "layer": layer,
                "status": status,
                "rows_affected": rows,
                "duration_ms": duration_ms,
                "error": error,
            }
        )
        if status == "failed":
            break  # downstream models depend on this one
    return results


def model_run_history(
    conn: sqlite3.Connection, run_id: int | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    if run_id is None:
        rows = conn.execute(
            "SELECT * FROM model_runs ORDER BY model_run_id DESC LIMIT ?", (limit,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM model_runs WHERE run_id = ? ORDER BY model_run_id", (run_id,)
        ).fetchall()
    return [dict(row) for row in rows]
