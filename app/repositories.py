"""Thin data-access helpers over the raw and bookkeeping tables."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from app.db import RAW_TABLES, row_count


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def insert_raw_rows(
    conn: sqlite3.Connection,
    table: str,
    columns: tuple[str, ...],
    rows: list[dict[str, Any]],
    source: str,
) -> int:
    """Insert validated records with lineage columns. Returns rows inserted."""
    if not rows:
        return 0
    loaded_at = utcnow_iso()
    all_columns = (*columns, "source", "loaded_at")
    placeholders = ", ".join("?" for _ in all_columns)
    sql = f"INSERT INTO {table} ({', '.join(all_columns)}) VALUES ({placeholders})"
    values = [
        tuple(_serialise(row.get(col)) for col in columns) + (source, loaded_at)
        for row in rows
    ]
    conn.executemany(sql, values)
    conn.commit()
    return len(values)


def _serialise(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def raw_counts(conn: sqlite3.Connection) -> dict[str, int]:
    return {table: row_count(conn, table) for table in RAW_TABLES}


def latest_loaded_at(conn: sqlite3.Connection, table: str) -> str | None:
    row = conn.execute(f"SELECT MAX(loaded_at) FROM {table}").fetchone()
    return row[0] if row else None
