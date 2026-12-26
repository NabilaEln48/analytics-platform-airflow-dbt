select
    order_date,
    count(*) as order_count,
    count(distinct customer_id) as customer_count,
    sum(units) as units,
    sum(net_revenue_cents) as revenue_cents,
    sum(net_revenue_cents)::numeric / count(*) as avg_order_value_cents
from {{ ref('fct_orders') }}
where is_revenue = 1
group by order_date
