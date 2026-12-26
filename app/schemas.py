"""Pydantic schemas for raw record ingestion and API responses."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ORDER_STATUSES = ("placed", "paid", "shipped", "delivered", "cancelled", "refunded")
EVENT_TYPES = ("page_view", "product_view", "add_to_cart", "checkout_started", "purchase")
CHANNELS = ("web", "mobile", "marketplace", "store")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CustomerRecord(BaseModel):
    customer_id: str = Field(min_length=1)
    email: str
    full_name: str = Field(min_length=1)
    country: str = Field(min_length=2, max_length=2)
    signup_date: date

    @field_validator("email")
    @classmethod
    def _email_shape(cls, value: str) -> str:
        if not _EMAIL_RE.match(value.strip()):
            raise ValueError("email must look like name@example.com")
        return value.strip().lower()

    @field_validator("country")
    @classmethod
    def _country_upper(cls, value: str) -> str:
        return value.strip().upper()


class ProductRecord(BaseModel):
    product_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    price_cents: int = Field(ge=0)


class OrderRecord(BaseModel):
    order_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    ordered_at: datetime
    status: Literal["placed", "paid", "shipped", "delivered", "cancelled", "refunded"]
    currency: str = Field(min_length=3, max_length=3)
    channel: Literal["web", "mobile", "marketplace", "store"] = "web"

    @field_validator("currency")
    @classmethod
    def _currency_upper(cls, value: str) -> str:
        return value.strip().upper()


class OrderItemRecord(BaseModel):
    order_item_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    product_id: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    unit_price_cents: int = Field(ge=0)
    discount_cents: int = Field(default=0, ge=0)

    @field_validator("discount_cents")
    @classmethod
    def _discount_not_above_gross(cls, value: int, info: Any) -> int:
        qty = info.data.get("quantity")
        unit = info.data.get("unit_price_cents")
        if qty is not None and unit is not None and value > qty * unit:
            raise ValueError("discount_cents cannot exceed quantity * unit_price_cents")
        return value


class EventRecord(BaseModel):
    event_id: str = Field(min_length=1)
    customer_id: str | None = None
    session_id: str = Field(min_length=1)
    event_type: Literal[
        "page_view", "product_view", "add_to_cart", "checkout_started", "purchase"
    ]
    product_id: str | None = None
    occurred_at: datetime


RECORD_MODELS: dict[str, type[BaseModel]] = {
    "customers": CustomerRecord,
    "products": ProductRecord,
    "orders": OrderRecord,
    "order-items": OrderItemRecord,
    "events": EventRecord,
}

# entity -> (raw table, columns in insert order)
ENTITY_TABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "customers": ("raw_customers", ("customer_id", "email", "full_name", "country", "signup_date")),
    "products": ("raw_products", ("product_id", "sku", "name", "category", "price_cents")),
    "orders": ("raw_orders", ("order_id", "customer_id", "ordered_at", "status", "currency", "channel")),
    "order-items": ("raw_order_items", ("order_item_id", "order_id", "product_id", "quantity", "unit_price_cents", "discount_cents")),
    "events": ("raw_events", ("event_id", "customer_id", "session_id", "event_type", "product_id", "occurred_at")),
}


class IngestBatch(BaseModel):
    source: str = Field(default="api", min_length=1)
    records: list[dict[str, Any]] = Field(min_length=1)


class IngestResult(BaseModel):
    entity: str
    source: str
    accepted: int
    rejected: int
    errors: list[dict[str, Any]] = []


class PipelineRunRequest(BaseModel):
    seed: bool = True
    trigger: str = "api"
