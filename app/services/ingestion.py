"""Batch ingestion with per-record validation.

A bad record never kills the batch: each record is validated on its own,
valid records land in the raw table with lineage, and rejected records
come back with their index and the validation errors.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from pydantic import ValidationError

from app.repositories import insert_raw_rows, raw_counts
from app.schemas import ENTITY_TABLES, RECORD_MODELS


class UnknownEntityError(ValueError):
    pass


def ingest_batch(
    conn: sqlite3.Connection,
    entity: str,
    records: list[dict[str, Any]],
    source: str = "api",
) -> dict[str, Any]:
    if entity not in RECORD_MODELS:
        raise UnknownEntityError(
            f"unknown entity '{entity}'; expected one of {sorted(RECORD_MODELS)}"
        )
    model = RECORD_MODELS[entity]
    table, columns = ENTITY_TABLES[entity]

    valid: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        try:
            parsed = model.model_validate(record)
        except ValidationError as exc:
            errors.append(
                {
                    "index": index,
                    "errors": [
                        {"field": ".".join(str(p) for p in err["loc"]), "message": err["msg"]}
                        for err in exc.errors()
                    ],
                }
            )
            continue
        valid.append(parsed.model_dump())

    accepted = insert_raw_rows(conn, table, columns, valid, source)
    return {
        "entity": entity,
        "source": source,
        "accepted": accepted,
        "rejected": len(errors),
        "errors": errors,
    }


def ingestion_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    counts = raw_counts(conn)
    return {"raw_tables": counts, "total_raw_rows": sum(counts.values())}
