select
    c.customer_id,
    c.email,
    c.full_name,
    c.country,
    c.signup_date,
    co.total_orders,
    co.revenue_orders as frequency,
    co.first_order_date,
    co.last_order_date,
    co.monetary_cents,
    {{ cents_to_dollars('co.monetary_cents') }} as monetary_dollars,
    case
        when co.last_order_date is null then null
        else (select max(order_date) from {{ ref('stg_orders') }}
              where status in {{ revenue_statuses() }}) - co.last_order_date
    end as recency_days,
    case when co.revenue_orders >= 2 then 1 else 0 end as is_returning,
    case
        when co.revenue_orders = 0 then 'no_purchase'
        when co.revenue_orders >= 2 and co.monetary_cents >= 15000 then 'champion'
        when co.revenue_orders >= 2 then 'loyal'
        when co.revenue_orders = 1 then 'new'
        else 'other'
    end as segment
from {{ ref('stg_customers') }} c
join {{ ref('int_customer_orders') }} co on co.customer_id = c.customer_id
