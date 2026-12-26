select
    i.order_item_id,
    i.order_id,
    i.product_id,
    p.name as product_name,
    p.category as product_category,
    o.customer_id,
    o.order_date,
    o.order_month,
    o.status,
    o.channel,
    i.quantity,
    i.unit_price_cents,
    i.discount_cents,
    i.quantity * i.unit_price_cents as line_gross_cents,
    i.quantity * i.unit_price_cents - i.discount_cents as line_net_cents,
    case when o.status in {{ revenue_statuses() }} then 1 else 0 end as is_revenue
from {{ ref('stg_order_items') }} i
join {{ ref('stg_orders') }} o on o.order_id = i.order_id
left join {{ ref('stg_products') }} p on p.product_id = i.product_id
