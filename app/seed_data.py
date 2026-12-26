"""Deterministic SAMPLE seed data (labelled as such everywhere it lands).

This is invented demo data so a fresh clone can run the full pipeline
end to end. It is not real customer data and no metrics in this repo
are derived from anything other than these rows. Amounts are cents.
"""

SAMPLE_CUSTOMERS = [
    {"customer_id": "cust-001", "email": "ada@example.com", "full_name": "Ada Sample", "country": "CA", "signup_date": "2025-11-02"},
    {"customer_id": "cust-002", "email": "ben@example.com", "full_name": "Ben Sample", "country": "CA", "signup_date": "2025-12-14"},
    {"customer_id": "cust-003", "email": "cyd@example.com", "full_name": "Cyd Sample", "country": "US", "signup_date": "2026-01-03"},
    {"customer_id": "cust-004", "email": "dee@example.com", "full_name": "Dee Sample", "country": "US", "signup_date": "2026-02-21"},
    {"customer_id": "cust-005", "email": "eli@example.com", "full_name": "Eli Sample", "country": "CA", "signup_date": "2026-03-01"},
    {"customer_id": "cust-006", "email": "fay@example.com", "full_name": "Fay Sample", "country": "FR", "signup_date": "2025-10-19"},
]

SAMPLE_PRODUCTS = [
    {"product_id": "prod-001", "sku": "KB-001", "name": "Mechanical Keyboard", "category": "electronics", "price_cents": 5000},
    {"product_id": "prod-002", "sku": "MS-002", "name": "Wireless Mouse", "category": "electronics", "price_cents": 3000},
    {"product_id": "prod-003", "sku": "NB-003", "name": "Notebook", "category": "stationery", "price_cents": 2000},
    {"product_id": "prod-004", "sku": "CH-004", "name": "Desk Chair", "category": "furniture", "price_cents": 10000},
    {"product_id": "prod-005", "sku": "MG-005", "name": "Coffee Mug", "category": "kitchen", "price_cents": 1500},
]

SAMPLE_ORDERS = [
    {"order_id": "ord-001", "customer_id": "cust-001", "ordered_at": "2026-01-05T10:00:00", "status": "paid", "currency": "CAD", "channel": "web"},
    {"order_id": "ord-002", "customer_id": "cust-001", "ordered_at": "2026-02-10T11:00:00", "status": "delivered", "currency": "CAD", "channel": "web"},
    {"order_id": "ord-003", "customer_id": "cust-002", "ordered_at": "2026-01-07T09:30:00", "status": "paid", "currency": "CAD", "channel": "mobile"},
    {"order_id": "ord-004", "customer_id": "cust-003", "ordered_at": "2026-01-15T14:00:00", "status": "cancelled", "currency": "USD", "channel": "web"},
    {"order_id": "ord-005", "customer_id": "cust-002", "ordered_at": "2026-03-02T08:15:00", "status": "shipped", "currency": "CAD", "channel": "web"},
    {"order_id": "ord-006", "customer_id": "cust-004", "ordered_at": "2026-03-05T16:45:00", "status": "placed", "currency": "USD", "channel": "marketplace"},
    {"order_id": "ord-007", "customer_id": "cust-005", "ordered_at": "2026-03-06T12:00:00", "status": "paid", "currency": "CAD", "channel": "mobile"},
    {"order_id": "ord-008", "customer_id": "cust-006", "ordered_at": "2026-01-20T13:20:00", "status": "refunded", "currency": "EUR", "channel": "web"},
]

SAMPLE_ORDER_ITEMS = [
    {"order_item_id": "item-001", "order_id": "ord-001", "product_id": "prod-001", "quantity": 2, "unit_price_cents": 5000, "discount_cents": 1000},
    {"order_item_id": "item-002", "order_id": "ord-001", "product_id": "prod-002", "quantity": 1, "unit_price_cents": 3000, "discount_cents": 0},
    {"order_item_id": "item-003", "order_id": "ord-002", "product_id": "prod-001", "quantity": 1, "unit_price_cents": 5000, "discount_cents": 0},
    {"order_item_id": "item-004", "order_id": "ord-003", "product_id": "prod-003", "quantity": 3, "unit_price_cents": 2000, "discount_cents": 0},
    {"order_item_id": "item-005", "order_id": "ord-004", "product_id": "prod-004", "quantity": 1, "unit_price_cents": 10000, "discount_cents": 0},
    {"order_item_id": "item-006", "order_id": "ord-005", "product_id": "prod-002", "quantity": 1, "unit_price_cents": 3000, "discount_cents": 0},
    {"order_item_id": "item-007", "order_id": "ord-005", "product_id": "prod-003", "quantity": 2, "unit_price_cents": 2000, "discount_cents": 0},
    {"order_item_id": "item-008", "order_id": "ord-006", "product_id": "prod-005", "quantity": 1, "unit_price_cents": 1500, "discount_cents": 0},
    {"order_item_id": "item-009", "order_id": "ord-007", "product_id": "prod-005", "quantity": 4, "unit_price_cents": 1500, "discount_cents": 500},
    {"order_item_id": "item-010", "order_id": "ord-008", "product_id": "prod-001", "quantity": 1, "unit_price_cents": 5000, "discount_cents": 0},
]


def _event(n: int, session: str, event_type: str, customer: str | None = None) -> dict:
    return {
        "event_id": f"evt-{n:03d}",
        "customer_id": customer,
        "session_id": session,
        "event_type": event_type,
        "product_id": "prod-001" if event_type == "product_view" else None,
        "occurred_at": f"2026-03-0{min(n, 9)}T10:00:00",
    }


# Funnel by distinct session: page_view 6, product_view 5, add_to_cart 4,
# checkout_started 3, purchase 2.
SAMPLE_EVENTS = [
    _event(1, "sess-1", "page_view", "cust-001"), _event(2, "sess-1", "product_view", "cust-001"),
    _event(3, "sess-1", "add_to_cart", "cust-001"), _event(4, "sess-1", "checkout_started", "cust-001"),
    _event(5, "sess-1", "purchase", "cust-001"),
    _event(6, "sess-2", "page_view"), _event(7, "sess-2", "product_view"), _event(8, "sess-2", "add_to_cart"),
    _event(9, "sess-3", "page_view"), _event(10, "sess-3", "product_view"),
    _event(11, "sess-4", "page_view"),
    _event(12, "sess-5", "page_view", "cust-005"), _event(13, "sess-5", "product_view", "cust-005"),
    _event(14, "sess-5", "add_to_cart", "cust-005"), _event(15, "sess-5", "checkout_started", "cust-005"),
    _event(16, "sess-5", "purchase", "cust-005"),
    _event(17, "sess-6", "page_view"), _event(18, "sess-6", "product_view"),
    _event(19, "sess-6", "add_to_cart"), _event(20, "sess-6", "checkout_started"),
]

SAMPLE_DATA: dict[str, list[dict]] = {
    "customers": SAMPLE_CUSTOMERS,
    "products": SAMPLE_PRODUCTS,
    "orders": SAMPLE_ORDERS,
    "order-items": SAMPLE_ORDER_ITEMS,
    "events": SAMPLE_EVENTS,
}
SEED_SOURCE = "seed-sample-data"
