"""Pipeline run and data-quality endpoints."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings
from app.deps import get_conn, get_settings
from app.schemas import PipelineRunRequest
from app.services.pipeline import get_run, list_runs, run_pipeline
from app.services.quality import quality_results, run_quality_checks
from app.services.transformations import run_transformations

router = APIRouter(tags=["pipeline"])


@router.post("/pipeline/runs", status_code=201)
def trigger_run(
    request: PipelineRunRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    return run_pipeline(conn, settings, seed=request.seed, trigger=request.trigger)


@router.get("/pipeline/runs")
def runs(conn: sqlite3.Connection = Depends(get_conn)):
    return {"runs": list_runs(conn)}


@router.get("/pipeline/runs/{run_id}")
def run_detail(run_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    run = get_run(conn, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"pipeline run {run_id} not found")
    return run


@router.post("/pipeline/transform")
def transform(conn: sqlite3.Connection = Depends(get_conn)):
    models = run_transformations(conn)
    return {
        "models": models,
        "succeeded": sum(1 for m in models if m["status"] == "success"),
        "failed": sum(1 for m in models if m["status"] == "failed"),
    }


@router.post("/quality/run")
def quality_run(
    conn: sqlite3.Connection = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    checks = run_quality_checks(
        conn,
        freshness_threshold_hours=settings.freshness_threshold_hours,
        drop_threshold=settings.row_count_drop_threshold,
    )
    return {
        "checks": checks,
        "passed": sum(1 for c in checks if c["status"] == "pass"),
        "failed": sum(1 for c in checks if c["status"] == "fail"),
    }


@router.get("/quality/results")
def quality(conn: sqlite3.Connection = Depends(get_conn)):
    return {"results": quality_results(conn)}
