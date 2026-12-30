{{ config(
    partition_by=by_day('order_date'),
    cluster_by=cluster(['model', 'channel'])
) }}
-- Credit per order, visit and model. The weights of an order add up to 1 in each model.
-- Orders without a usable visit keep their revenue under 'Not trackable'.
with ranked as (
    select t.*,
        max(case when channel <> 'Direct' then position end) over (partition by order_id) as last_paid_or_owned,
        power(0.5, days_before_order / {{ var('half_life_days') }}) as decay
    from {{ ref('int_touchpoints') }} as t
),

weights as (
    select order_id, session_key, channel, 'first_click' as model,
        case when position = 1 then 1.0 else 0.0 end as weight from ranked
    union all
    select order_id, session_key, channel, 'last_click' as model,
        case when position = touches then 1.0 else 0.0 end as weight from ranked
    union all
    select order_id, session_key, channel, 'last_non_direct' as model,
        case when position = coalesce(last_paid_or_owned, touches) then 1.0 else 0.0 end as weight from ranked
    union all
    select order_id, session_key, channel, 'linear' as model, 1.0 / touches as weight from ranked
    union all
    select order_id, session_key, channel, 'time_decay' as model,
        decay / sum(decay) over (partition by order_id) as weight from ranked
    union all
    select order_id, session_key, channel, 'position_based' as model,
        case
            when touches = 1 then 1.0
            when touches = 2 then 0.5
            when position in (1, touches) then 0.4
            else 0.2 / (touches - 2)
        end as weight from ranked
),

models as (select distinct model from weights),

missing as (
    select o.order_id, cast(null as {{ dbt.type_string() }}) as session_key, 'Not trackable' as channel, m.model, 1.0 as weight
    from {{ ref('stg_shop__orders') }} as o
    cross join models as m
    where o.order_id not in (select t.order_id from {{ ref('int_touchpoints') }} as t)
)

select
    o.order_date, w.order_id, w.session_key, w.channel, w.model,
    cast(w.weight as {{ dbt.type_float() }}) as weight,
    cast(w.weight * o.revenue_net as {{ dbt.type_float() }}) as revenue_net,
    cast(w.weight * o.revenue_net_kept as {{ dbt.type_float() }}) as revenue_net_kept
from (
    select order_id, session_key, channel, model, weight from weights where weight > 0
    union all
    select order_id, session_key, channel, model, weight from missing
) as w
inner join {{ ref('stg_shop__orders') }} as o on o.order_id = w.order_id
