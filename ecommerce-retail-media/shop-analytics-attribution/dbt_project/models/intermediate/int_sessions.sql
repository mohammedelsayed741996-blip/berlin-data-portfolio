-- One row per visit with its marketing channel.
with first_event as (
    select * from (
        select *,
            row_number() over (partition by session_key order by event_us, event_name desc, source, campaign) as rn
        from {{ ref('int_events_sessionised') }}
        where not is_payment_return
    ) as x
    where rn = 1
),

activity as (
    select
        session_key,
        count(*) as events,
        max(case when event_name = 'view_item' then 1 else 0 end) as viewed_item,
        max(case when event_name = 'add_to_cart' then 1 else 0 end) as added_to_cart,
        max(case when event_name = 'begin_checkout' then 1 else 0 end) as began_checkout,
        max(case when event_name = 'purchase' then 1 else 0 end) as purchased,
        max(case when ga_session_id is null then 1 else 0 end) as was_rebuilt
    from {{ ref('int_events_sessionised') }}
    group by session_key
)

select
    f.session_key,
    f.user_pseudo_id,
    f.event_date as session_date,
    f.event_us as started_us,
    f.device_category,
    f.source, f.medium, f.campaign,
    case when f.source is null then 'Direct' else coalesce(m.channel, 'Unassigned') end as channel,
    a.events, a.viewed_item, a.added_to_cart, a.began_checkout, a.purchased, a.was_rebuilt
from first_event as f
inner join activity as a on a.session_key = f.session_key
left join {{ ref('channel_mapping') }} as m
    on m.source = f.source and m.medium = f.medium and coalesce(f.campaign, '') like m.campaign_like
