-- One row per order with revenue net of VAT, before and after returns.
select
    o.order_id,
    o.order_ts as order_us,
    o.order_date,
    o.revenue_gross,
    sum(i.price_gross) / 1.19 as revenue_net,
    sum(case when i.returned then 0 else i.price_gross end) / 1.19 as revenue_net_kept
from {{ source('shop', 'orders') }} as o
inner join {{ source('shop', 'order_items') }} as i on i.order_id = o.order_id
group by o.order_id, o.order_ts, o.order_date, o.revenue_gross
