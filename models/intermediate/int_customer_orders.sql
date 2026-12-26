select
    c.customer_id,
    count(distinct o.order_id) as total_orders,
    count(distinct case when o.status in {{ revenue_statuses() }} then o.order_id end)
        as revenue_orders,
    min(case when o.status in {{ revenue_statuses() }} then o.order_date end)
        as first_order_date,
    max(case when o.status in {{ revenue_statuses() }} then o.order_date end)
        as last_order_date,
    coalesce(sum(case when e.is_revenue = 1 then e.line_net_cents end), 0)
        as monetary_cents
from {{ ref('stg_customers') }} c
left join {{ ref('stg_orders') }} o on o.customer_id = c.customer_id
left join {{ ref('int_order_items_enriched') }} e on e.order_id = o.order_id
group by c.customer_id
