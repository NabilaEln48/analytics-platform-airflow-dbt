select
    p.product_id,
    p.sku,
    p.name,
    p.category,
    p.price_cents,
    coalesce(sum(case when e.is_revenue = 1 then e.quantity end), 0) as units_sold,
    coalesce(sum(case when e.is_revenue = 1 then e.line_net_cents end), 0)
        as revenue_cents,
    count(distinct case when e.is_revenue = 1 then e.order_id end) as order_count
from {{ ref('stg_products') }} p
left join {{ ref('int_order_items_enriched') }} e on e.product_id = p.product_id
group by p.product_id, p.sku, p.name, p.category, p.price_cents
