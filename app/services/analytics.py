"""Analytics queries over the marts (real SQL aggregations).

Every function tolerates marts that have not been built yet by
returning empty/zero results, so the API works before the first run.
Amounts are integer cents unless a field says otherwise.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.db import table_exists
from app.schemas import EVENT_TYPES


def _rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def overview(conn: sqlite3.Connection) -> dict[str, Any]:
    if not table_exists(conn, "fct_orders"):
        return {"built": False, "total_revenue_cents": 0, "revenue_orders": 0,
                "customers": 0, "products": 0, "avg_order_value_cents": 0}
    row = conn.execute(
        "SELECT COALESCE(SUM(net_revenue_cents), 0), COUNT(*) FROM fct_orders"
        " WHERE is_revenue = 1"
    ).fetchone()
    revenue, orders = int(row[0]), int(row[1])
    return {
        "built": True,
        "total_revenue_cents": revenue,
        "revenue_orders": orders,
        "customers": int(conn.execute("SELECT COUNT(*) FROM dim_customers").fetchone()[0]),
        "products": int(conn.execute("SELECT COUNT(*) FROM dim_products").fetchone()[0]),
        "avg_order_value_cents": round(revenue / orders, 2) if orders else 0,
    }


def revenue(conn: sqlite3.Connection, granularity: str = "day") -> list[dict[str, Any]]:
    if granularity not in ("day", "month"):
        raise ValueError("granularity must be 'day' or 'month'")
    if not table_exists(conn, "fct_orders"):
        return []
    period = "order_date" if granularity == "day" else "order_month"
    return _rows(
        conn,
        f"SELECT {period} AS period, COUNT(*) AS order_count,"
        " COUNT(DISTINCT customer_id) AS customer_count,"
        " SUM(net_revenue_cents) AS revenue_cents,"
        " CAST(SUM(net_revenue_cents) AS REAL) / COUNT(*) AS avg_order_value_cents"
        f" FROM fct_orders WHERE is_revenue = 1 GROUP BY {period} ORDER BY period",
    )


def top_products(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    if not table_exists(conn, "dim_products"):
        return []
    return _rows(
        conn,
        "SELECT product_id, sku, name, category, units_sold, revenue_cents, order_count"
        " FROM dim_products ORDER BY revenue_cents DESC, product_id LIMIT ?",
        (limit,),
    )


def customer_segments(conn: sqlite3.Connection) -> dict[str, Any]:
    if not table_exists(conn, "dim_customers"):
        return {"segments": [], "customers": []}
    segments = _rows(
        conn,
        "SELECT segment, COUNT(*) AS customer_count,"
        " COALESCE(SUM(monetary_cents), 0) AS monetary_cents"
        " FROM dim_customers GROUP BY segment ORDER BY segment",
    )
    customers = _rows(
        conn,
        "SELECT customer_id, email, country, frequency, recency_days,"
        " monetary_cents, is_returning, segment FROM dim_customers"
        " ORDER BY monetary_cents DESC, customer_id",
    )
    return {"segments": segments, "customers": customers}


def funnel(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Distinct sessions reaching each funnel step, with conversion rates."""
    counts: dict[str, int] = {step: 0 for step in EVENT_TYPES}
    if table_exists(conn, "stg_events"):
        for row in _rows(
            conn,
            "SELECT event_type, COUNT(DISTINCT session_id) AS sessions"
            " FROM stg_events GROUP BY event_type",
        ):
            counts[row["event_type"]] = int(row["sessions"])
    steps = []
    first = counts[EVENT_TYPES[0]] or 0
    previous: int | None = None
    for step in EVENT_TYPES:
        sessions = counts[step]
        steps.append(
            {
                "step": step,
                "sessions": sessions,
                "conversion_from_previous": (
                    round(sessions / previous, 4) if previous else None
                ),
                "conversion_from_start": (
                    round(sessions / first, 4) if first else None
                ),
            }
        )
        previous = sessions
    return steps


def cohort_retention(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Cohorts by first revenue-order month; customers active per month offset."""
    if not table_exists(conn, "fct_orders"):
        return []
    rows = _rows(
        conn,
        """
        WITH firsts AS (
            SELECT customer_id, MIN(order_month) AS cohort_month
            FROM fct_orders WHERE is_revenue = 1 GROUP BY customer_id
        )
        SELECT f.cohort_month,
               CAST((strftime('%Y', o.order_date) - strftime('%Y', f.cohort_month || '-01')) * 12
                    + (strftime('%m', o.order_date) - strftime('%m', f.cohort_month || '-01'))
                    AS INTEGER) AS month_offset,
               COUNT(DISTINCT o.customer_id) AS active_customers
        FROM firsts f
        JOIN fct_orders o ON o.customer_id = f.customer_id AND o.is_revenue = 1
        GROUP BY f.cohort_month, month_offset
        ORDER BY f.cohort_month, month_offset
        """,
    )
    cohorts: dict[str, dict[str, Any]] = {}
    for row in rows:
        cohort = cohorts.setdefault(
            row["cohort_month"],
            {"cohort_month": row["cohort_month"], "cohort_size": 0, "activity": []},
        )
        if row["month_offset"] == 0:
            cohort["cohort_size"] = row["active_customers"]
        cohort["activity"].append(
            {
                "month_offset": row["month_offset"],
                "active_customers": row["active_customers"],
                "retention_rate": None,  # filled below once size is known
            }
        )
    for cohort in cohorts.values():
        size = cohort["cohort_size"]
        for point in cohort["activity"]:
            point["retention_rate"] = (
                round(point["active_customers"] / size, 4) if size else None
            )
    return list(cohorts.values())
