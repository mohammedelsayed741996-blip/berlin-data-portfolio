-- Events of consenting shoppers with a usable session key.
-- Two repairs: a missing ga_session_id is rebuilt with the 30-minute rule, and the
-- session a payment page opens on its way back is joined to the visit before it.
with events as (
    select * from {{ ref('stg_ga4__events') }}
    where user_pseudo_id is not null and not is_internal
),

gaps as (
    select *,
        case when ga_session_id is null and event_us - coalesce(
            lag(event_us) over (partition by user_pseudo_id, ga_session_id is null order by event_us, event_name), 0
        ) > 1800000000 then 1 else 0 end as opens_visit
    from events
),

numbered as (
    select *,
        sum(opens_visit) over (
            partition by user_pseudo_id, ga_session_id is null
            order by event_us, event_name rows between unbounded preceding and current row
        ) as rebuilt_no
    from gaps
),

keyed as (
    select *,
        case when ga_session_id is not null
            then concat(user_pseudo_id, '-', cast(ga_session_id as {{ dbt.type_string() }}))
            else concat(user_pseudo_id, '-r', cast(rebuilt_no as {{ dbt.type_string() }}))
        end as raw_session_key,
        coalesce(source in (select p.source from {{ ref('payment_referrers') }} as p), false) as is_payment_return
    from numbered
),

visits as (
    -- payment returns stay in the group of the last normal event before them
    select *,
        sum(case when is_payment_return then 0 else 1 end) over (
            partition by user_pseudo_id order by event_us, event_name
            rows between unbounded preceding and current row
        ) as normal_event_no
    from keyed
)

select
    event_date, event_us, event_name, user_pseudo_id, ga_session_id, device_category,
    source, medium, campaign, medium_as_tagged, transaction_id, purchase_value, promotion_id,
    raw_session_key,
    is_payment_return,
    coalesce(
        max(case when not is_payment_return then raw_session_key end)
            over (partition by user_pseudo_id, normal_event_no),
        raw_session_key
    ) as session_key
from visits
