with deduped as (
    {{ dedupe_latest(source('raw', 'raw_customers'), 'customer_id') }}
)

select
    customer_id,
    lower(trim(email)) as email,
    trim(full_name) as full_name,
    upper(country) as country,
    signup_date::date as signup_date,
    source,
    loaded_at
from deduped
