with deduped as (
    {{ dedupe_latest(source('raw', 'raw_orders'), 'order_id') }}
)

select
    order_id,
    customer_id,
    ordered_at::timestamp as ordered_at,
    ordered_at::date as order_date,
    to_char(ordered_at::timestamp, 'YYYY-MM') as order_month,
    lower(status) as status,
    upper(currency) as currency,
    lower(channel) as channel,
    source,
    loaded_at
from deduped
