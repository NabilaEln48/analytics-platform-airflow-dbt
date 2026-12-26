"""FastAPI application factory.

Run locally:  uvicorn app.main:app --reload
The app holds one SQLite connection (WAL mode); tests build isolated
apps against temporary database files via ``create_app(db_path=...)``.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from app import __version__
from app.config import Settings
from app.db import connect, init_db
from app.routes import analytics, ingestion, pipeline


def create_app(db_path: str | Path | None = None) -> FastAPI:
    settings = Settings.from_env(db_path)
    conn = connect(settings.db_path)
    init_db(conn)

    app = FastAPI(
        title="Analytics Platform",
        version=__version__,
        description=(
            "Airflow + dbt style ELT analytics platform. Locally it runs on "
            "FastAPI + SQLite with a transformation runner that mirrors the "
            "dbt models; the dbt project and Airflow DAGs in this repo are "
            "the deployment artefacts for a real warehouse/scheduler."
        ),
    )
    app.state.settings = settings
    app.state.conn = conn

    @app.get("/health", tags=["health"])
    def health() -> dict:
        conn.execute("SELECT 1")
        return {"status": "ok", "version": __version__, "database": "sqlite"}

    app.include_router(ingestion.router)
    app.include_router(analytics.router)
    app.include_router(pipeline.router)
    return app


app = create_app()
