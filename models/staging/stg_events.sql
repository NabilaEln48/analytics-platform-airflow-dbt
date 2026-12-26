with deduped as (
    {{ dedupe_latest(source('raw', 'raw_events'), 'event_id') }}
)

select
    event_id,
    customer_id,
    session_id,
    lower(event_type) as event_type,
    product_id,
    occurred_at::timestamp as occurred_at,
    occurred_at::date as event_date,
    source,
    loaded_at
from deduped
