"""Pipeline orchestration: (optional seed) -> transform -> quality.

This is the local equivalent of the Airflow DAG in ``dags/`` — the same
step order, run synchronously and recorded in ``pipeline_runs`` with
per-model and per-check detail attached.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.config import Settings
from app.repositories import utcnow_iso
from app.services.quality import quality_results, run_quality_checks
from app.services.seed import load_seed
from app.services.transformations import model_run_history, run_transformations


def run_pipeline(
    conn: sqlite3.Connection,
    settings: Settings,
    seed: bool = True,
    trigger: str = "api",
) -> dict[str, Any]:
    cursor = conn.execute(
        "INSERT INTO pipeline_runs (trigger, status, started_at) VALUES (?, 'running', ?)",
        (trigger, utcnow_iso()),
    )
    run_id = int(cursor.lastrowid)
    conn.commit()

    ingested = rejected = 0
    error: str | None = None
    models: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    try:
        if seed:
            seed_result = load_seed(conn)
            ingested, rejected = seed_result["accepted"], seed_result["rejected"]
        models = run_transformations(conn, run_id=run_id)
        failed_models = [m for m in models if m["status"] == "failed"]
        if failed_models:
            error = f"model {failed_models[0]['model_name']} failed: {failed_models[0]['error']}"
        else:
            checks = run_quality_checks(
                conn,
                run_id=run_id,
                freshness_threshold_hours=settings.freshness_threshold_hours,
                drop_threshold=settings.row_count_drop_threshold,
            )
    except Exception as exc:  # recorded on the run, not swallowed silently
        error = str(exc)

    models_ok = sum(1 for m in models if m["status"] == "success")
    models_failed = sum(1 for m in models if m["status"] == "failed")
    checks_passed = sum(1 for c in checks if c["status"] == "pass")
    checks_failed = sum(1 for c in checks if c["status"] == "fail")
    status = "failed" if error else ("success" if checks_failed == 0 else "success_with_warnings")
    conn.execute(
        "UPDATE pipeline_runs SET status = ?, finished_at = ?, records_ingested = ?,"
        " records_rejected = ?, models_succeeded = ?, models_failed = ?,"
        " checks_passed = ?, checks_failed = ?, error = ? WHERE run_id = ?",
        (status, utcnow_iso(), ingested, rejected, models_ok, models_failed,
         checks_passed, checks_failed, error, run_id),
    )
    conn.commit()
    return get_run(conn, run_id)


def get_run(conn: sqlite3.Connection, run_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    if row is None:
        return None
    run = dict(row)
    run["models"] = model_run_history(conn, run_id=run_id)
    run["quality_checks"] = quality_results(conn, run_id=run_id)
    return run


def list_runs(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM pipeline_runs ORDER BY run_id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]
