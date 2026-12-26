"""Load the labelled sample data through the normal ingestion path.

Re-running the seed is safe: raw rows accumulate with lineage, and the
staging models de-duplicate by business key, so marts stay stable.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.seed_data import SAMPLE_DATA, SEED_SOURCE
from app.services.ingestion import ingest_batch


def load_seed(conn: sqlite3.Connection) -> dict[str, Any]:
    per_entity = {}
    accepted = rejected = 0
    for entity, records in SAMPLE_DATA.items():
        result = ingest_batch(conn, entity, [dict(r) for r in records], source=SEED_SOURCE)
        per_entity[entity] = result
        accepted += result["accepted"]
        rejected += result["rejected"]
    return {"accepted": accepted, "rejected": rejected, "entities": per_entity}
