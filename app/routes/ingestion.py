"""Raw ingestion endpoints.

Fixed paths (``/ingest/seed``, ``/ingest/stats``) are registered before
the parameterised ``/ingest/{entity}`` so they are not swallowed by it.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.deps import get_conn
from app.schemas import IngestBatch
from app.services.ingestion import UnknownEntityError, ingest_batch, ingestion_stats
from app.services.seed import load_seed

router = APIRouter(tags=["ingestion"])


@router.get("/ingest/stats")
def stats(conn: sqlite3.Connection = Depends(get_conn)):
    return ingestion_stats(conn)


@router.post("/ingest/seed")
def seed(conn: sqlite3.Connection = Depends(get_conn)):
    """Load the labelled sample data through the ingestion path."""
    result = load_seed(conn)
    return {"accepted": result["accepted"], "rejected": result["rejected"],
            "source": "seed-sample-data"}


@router.post("/ingest/{entity}")
def ingest(entity: str, batch: IngestBatch, conn: sqlite3.Connection = Depends(get_conn)):
    try:
        return ingest_batch(conn, entity, batch.records, source=batch.source)
    except UnknownEntityError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
