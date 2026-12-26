select
    o.order_id,
    o.customer_id,
    o.ordered_at,
    o.order_date,
    o.order_month,
    o.status,
    o.currency,
    o.channel,
    count(e.order_item_id) as item_count,
    coalesce(sum(e.quantity), 0) as units,
    coalesce(sum(e.line_gross_cents), 0) as gross_cents,
    coalesce(sum(e.discount_cents), 0) as discount_cents,
    coalesce(sum(e.line_net_cents), 0) as net_revenue_cents,
    {{ cents_to_dollars('coalesce(sum(e.line_net_cents), 0)') }} as net_revenue_dollars,
    case when o.status in {{ revenue_statuses() }} then 1 else 0 end as is_revenue
from {{ ref('stg_orders') }} o
left join {{ ref('int_order_items_enriched') }} e on e.order_id = o.order_id
group by o.order_id, o.customer_id, o.ordered_at, o.order_date,
         o.order_month, o.status, o.currency, o.channel
