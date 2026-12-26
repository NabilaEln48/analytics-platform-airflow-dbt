"""Analytics endpoints over the marts."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.deps import get_conn
from app.services import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
def overview(conn: sqlite3.Connection = Depends(get_conn)):
    return analytics.overview(conn)


@router.get("/revenue")
def revenue(
    granularity: str = Query(default="day", pattern="^(day|month)$"),
    conn: sqlite3.Connection = Depends(get_conn),
):
    try:
        return {"granularity": granularity, "periods": analytics.revenue(conn, granularity)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/top-products")
def top_products(
    limit: int = Query(default=10, ge=1, le=100),
    conn: sqlite3.Connection = Depends(get_conn),
):
    return {"products": analytics.top_products(conn, limit=limit)}


@router.get("/customer-segments")
def customer_segments(conn: sqlite3.Connection = Depends(get_conn)):
    return analytics.customer_segments(conn)


@router.get("/funnel")
def funnel(conn: sqlite3.Connection = Depends(get_conn)):
    return {"steps": analytics.funnel(conn)}


@router.get("/cohort-retention")
def cohort_retention(conn: sqlite3.Connection = Depends(get_conn)):
    return {"cohorts": analytics.cohort_retention(conn)}
