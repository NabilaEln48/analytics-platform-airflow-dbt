with deduped as (
    {{ dedupe_latest(source('raw', 'raw_order_items'), 'order_item_id') }}
)

select
    order_item_id,
    order_id,
    product_id,
    quantity,
    unit_price_cents,
    discount_cents,
    source,
    loaded_at
from deduped
