with deduped as (
    {{ dedupe_latest(source('raw', 'raw_products'), 'product_id') }}
)

select
    product_id,
    sku,
    trim(name) as name,
    lower(trim(category)) as category,
    price_cents,
    {{ cents_to_dollars('price_cents') }} as price_dollars,
    source,
    loaded_at
from deduped
