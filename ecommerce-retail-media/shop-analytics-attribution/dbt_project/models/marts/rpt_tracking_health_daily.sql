-- Does the tracking still agree with the shop database? One row per day.
with purchases as (
    select transaction_id, min(event_date) as event_date, count(*) as events, max(purchase_value) as value_tracked,
        max(case when has_consent then 1 else 0 end) as has_consent
    from {{ ref('stg_ga4__events') }}
    where event_name = 'purchase' and not is_internal
    group by transaction_id
),

orders as (
    select o.order_date as report_date,
        count(*) as orders,
        sum(case when p.transaction_id is null then 1 else 0 end) as orders_without_event,
        sum(case when p.has_consent = 0 then 1 else 0 end) as orders_without_consent,
        sum(coalesce(p.events, 1) - 1) as duplicate_purchase_events,
        sum(case when abs(p.value_tracked - o.revenue_gross) > 0.01 then 1 else 0 end) as orders_with_wrong_value,
        sum(o.revenue_gross) as revenue_shop,
        sum(p.value_tracked) as revenue_tracked
    from {{ ref('stg_shop__orders') }} as o
    left join purchases as p on p.transaction_id = o.order_id
    group by o.order_date
),

events as (
    select event_date as report_date,
        count(*) as events,
        sum(case when is_internal then 1 else 0 end) as internal_events,
        sum(case when is_internal and event_name = 'purchase' then 1 else 0 end) as test_orders,
        sum(case when ga_session_id is null and has_consent then 1 else 0 end) as events_without_session_id,
        sum(case when event_name = 'session_start' and has_consent
            and source in (select r.source from {{ ref('payment_referrers') }} as r) then 1 else 0 end) as payment_return_sessions,
        sum(case when event_name = 'session_start' and has_consent and medium_as_tagged <> medium then 1 else 0 end) as sessions_with_bad_tag
    from {{ ref('stg_ga4__events') }}
    group by event_date
)

select e.*, o.orders, o.orders_without_event, o.orders_without_consent, o.duplicate_purchase_events,
    o.orders_with_wrong_value, o.revenue_shop, o.revenue_tracked
from events as e
left join orders as o on o.report_date = e.report_date
