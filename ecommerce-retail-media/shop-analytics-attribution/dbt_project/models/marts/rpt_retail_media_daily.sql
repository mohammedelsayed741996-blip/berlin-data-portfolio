-- Partner report for sponsored products. A sale counts when the shopper clicked an ad of
-- the same brand in the 14 days before the order; the last such click gets the sale.
with clicks as (
    select e.user_pseudo_id, e.event_us, e.event_date, e.promotion_id as campaign_id, c.brand
    from {{ ref('int_events_sessionised') }} as e
    inner join {{ source('shop', 'rm_campaigns') }} as c on c.campaign_id = e.promotion_id
    where e.event_name = 'select_promotion'
),

sales as (
    select campaign_id, click_date as report_date, count(distinct order_id) as orders, sum(price_net) as sales_net
    from (
        select k.campaign_id, k.event_date as click_date, i.order_id, i.price_gross / 1.19 as price_net,
            row_number() over (partition by i.order_id, i.line order by k.event_us desc) as rn
        from {{ source('shop', 'order_items') }} as i
        inner join {{ source('shop', 'products') }} as p on p.product_id = i.product_id
        inner join {{ ref('int_order_visits') }} as o on o.order_id = i.order_id
        inner join clicks as k
            on k.user_pseudo_id = o.user_pseudo_id and k.brand = p.brand
            and k.event_us <= o.event_us and k.event_us >= o.event_us - {{ days_us(var('rm_click_days')) }}
    ) as x
    where rn = 1
    group by campaign_id, click_date
),

on_site as (
    select promotion_id as campaign_id, event_date as report_date,
        sum(case when event_name = 'view_promotion' then 1 else 0 end) as impressions_on_site,
        sum(case when event_name = 'select_promotion' then 1 else 0 end) as clicks_on_site
    from {{ ref('stg_ga4__events') }}
    where promotion_id is not null
    group by promotion_id, event_date
)

select
    a.served_date as report_date, a.campaign_id, c.brand,
    a.impressions, a.billed_clicks,
    coalesce(o.clicks_on_site, 0) as clicks_on_site,
    a.billed_clicks * c.cpc_eur as billed_eur,
    coalesce(s.orders, 0) as orders,
    cast(coalesce(s.sales_net, 0) as {{ dbt.type_float() }}) as sales_net,
    a.billed_clicks > 1.35 * coalesce(o.clicks_on_site, 0) and a.billed_clicks >= 20 as billing_check_failed
from {{ source('shop', 'rm_ad_server') }} as a
inner join {{ source('shop', 'rm_campaigns') }} as c on c.campaign_id = a.campaign_id
left join on_site as o on o.campaign_id = a.campaign_id and o.report_date = a.served_date
left join sales as s on s.campaign_id = a.campaign_id and s.report_date = a.served_date
