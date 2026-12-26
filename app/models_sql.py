"""Local transformation SQL, mirroring the dbt models in ``models/``.

The dbt project is the deployment artefact for a real warehouse; this
module defines equivalent SQLite SQL so the same layers
(staging -> intermediate -> marts) genuinely run locally and in CI
without dbt or Airflow installed. Keep the two in step: same model
names, same columns, same business rules (notably: revenue is only
recognised for paid / shipped / delivered orders, amounts in cents).
"""
from __future__ import annotations

_REVENUE = "('paid', 'shipped', 'delivered')"


def _dedupe(table: str, key: str, columns: str) -> str:
    return f"""
        SELECT {columns} FROM (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY {key} ORDER BY loaded_at DESC, rowid DESC
            ) AS _rn FROM {table}
        ) WHERE _rn = 1
    """


STAGING_MODELS: list[tuple[str, str]] = [
    ("stg_customers", _dedupe(
        "raw_customers", "customer_id",
        "customer_id, lower(trim(email)) AS email, trim(full_name) AS full_name, "
        "upper(country) AS country, signup_date, source, loaded_at",
    )),
    ("stg_products", _dedupe(
        "raw_products", "product_id",
        "product_id, sku, trim(name) AS name, lower(trim(category)) AS category, "
        "price_cents, source, loaded_at",
    )),
    ("stg_orders", _dedupe(
        "raw_orders", "order_id",
        "order_id, customer_id, ordered_at, date(ordered_at) AS order_date, "
        "strftime('%Y-%m', ordered_at) AS order_month, lower(status) AS status, "
        "upper(currency) AS currency, lower(channel) AS channel, source, loaded_at",
    )),
    ("stg_order_items", _dedupe(
        "raw_order_items", "order_item_id",
        "order_item_id, order_id, product_id, quantity, unit_price_cents, "
        "discount_cents, source, loaded_at",
    )),
    ("stg_events", _dedupe(
        "raw_events", "event_id",
        "event_id, customer_id, session_id, lower(event_type) AS event_type, "
        "product_id, occurred_at, date(occurred_at) AS event_date, source, loaded_at",
    )),
]

INTERMEDIATE_MODELS: list[tuple[str, str]] = [
    ("int_order_items_enriched", f"""
        SELECT
            i.order_item_id, i.order_id, i.product_id,
            p.name AS product_name, p.category AS product_category,
            o.customer_id, o.order_date, o.order_month, o.status, o.channel,
            i.quantity, i.unit_price_cents, i.discount_cents,
            i.quantity * i.unit_price_cents AS line_gross_cents,
            i.quantity * i.unit_price_cents - i.discount_cents AS line_net_cents,
            CASE WHEN o.status IN {_REVENUE} THEN 1 ELSE 0 END AS is_revenue
        FROM stg_order_items i
        JOIN stg_orders o ON o.order_id = i.order_id
        LEFT JOIN stg_products p ON p.product_id = i.product_id
    """),
    ("int_customer_orders", f"""
        SELECT
            c.customer_id,
            COUNT(DISTINCT o.order_id) AS total_orders,
            COUNT(DISTINCT CASE WHEN o.status IN {_REVENUE} THEN o.order_id END)
                AS revenue_orders,
            MIN(CASE WHEN o.status IN {_REVENUE} THEN o.order_date END) AS first_order_date,
            MAX(CASE WHEN o.status IN {_REVENUE} THEN o.order_date END) AS last_order_date,
            COALESCE(SUM(CASE WHEN e.is_revenue = 1 THEN e.line_net_cents END), 0)
                AS monetary_cents
        FROM stg_customers c
        LEFT JOIN stg_orders o ON o.customer_id = c.customer_id
        LEFT JOIN int_order_items_enriched e ON e.order_id = o.order_id
        GROUP BY c.customer_id
    """),
]

MART_MODELS: list[tuple[str, str]] = [
    ("dim_customers", f"""
        SELECT
            c.customer_id, c.email, c.full_name, c.country, c.signup_date,
            co.total_orders, co.revenue_orders AS frequency,
            co.first_order_date, co.last_order_date, co.monetary_cents,
            CASE WHEN co.last_order_date IS NULL THEN NULL
                 ELSE CAST(julianday((SELECT MAX(order_date) FROM stg_orders
                                      WHERE status IN {_REVENUE}))
                           - julianday(co.last_order_date) AS INTEGER)
            END AS recency_days,
            CASE WHEN co.revenue_orders >= 2 THEN 1 ELSE 0 END AS is_returning,
            CASE
                WHEN co.revenue_orders = 0 THEN 'no_purchase'
                WHEN co.revenue_orders >= 2 AND co.monetary_cents >= 15000 THEN 'champion'
                WHEN co.revenue_orders >= 2 THEN 'loyal'
                WHEN co.revenue_orders = 1 THEN 'new'
                ELSE 'other'
            END AS segment
        FROM stg_customers c
        JOIN int_customer_orders co ON co.customer_id = c.customer_id
    """),
    ("dim_products", """
        SELECT
            p.product_id, p.sku, p.name, p.category, p.price_cents,
            COALESCE(SUM(CASE WHEN e.is_revenue = 1 THEN e.quantity END), 0) AS units_sold,
            COALESCE(SUM(CASE WHEN e.is_revenue = 1 THEN e.line_net_cents END), 0)
                AS revenue_cents,
            COUNT(DISTINCT CASE WHEN e.is_revenue = 1 THEN e.order_id END) AS order_count
        FROM stg_products p
        LEFT JOIN int_order_items_enriched e ON e.product_id = p.product_id
        GROUP BY p.product_id, p.sku, p.name, p.category, p.price_cents
    """),
    ("fct_orders", f"""
        SELECT
            o.order_id, o.customer_id, o.ordered_at, o.order_date, o.order_month,
            o.status, o.currency, o.channel,
            COUNT(e.order_item_id) AS item_count,
            COALESCE(SUM(e.quantity), 0) AS units,
            COALESCE(SUM(e.line_gross_cents), 0) AS gross_cents,
            COALESCE(SUM(e.discount_cents), 0) AS discount_cents,
            COALESCE(SUM(e.line_net_cents), 0) AS net_revenue_cents,
            CASE WHEN o.status IN {_REVENUE} THEN 1 ELSE 0 END AS is_revenue
        FROM stg_orders o
        LEFT JOIN int_order_items_enriched e ON e.order_id = o.order_id
        GROUP BY o.order_id, o.customer_id, o.ordered_at, o.order_date,
                 o.order_month, o.status, o.currency, o.channel
    """),
    ("fct_daily_revenue", """
        SELECT
            order_date,
            COUNT(*) AS order_count,
            COUNT(DISTINCT customer_id) AS customer_count,
            SUM(units) AS units,
            SUM(net_revenue_cents) AS revenue_cents,
            CAST(SUM(net_revenue_cents) AS REAL) / COUNT(*) AS avg_order_value_cents
        FROM fct_orders
        WHERE is_revenue = 1
        GROUP BY order_date
    """),
]

# (model_name, layer, sql) in dependency order.
ALL_MODELS: list[tuple[str, str, str]] = (
    [(name, "staging", sql) for name, sql in STAGING_MODELS]
    + [(name, "intermediate", sql) for name, sql in INTERMEDIATE_MODELS]
    + [(name, "marts", sql) for name, sql in MART_MODELS]
)
