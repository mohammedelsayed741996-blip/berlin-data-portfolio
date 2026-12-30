-- Every visit in the 30 days up to an order, in time order.
select
    o.order_id,
    s.session_key,
    s.channel,
    s.started_us,
    (o.order_us - s.started_us) / 86400000000 as days_before_order,
    row_number() over (partition by o.order_id order by s.started_us, s.session_key) as position,
    count(*) over (partition by o.order_id) as touches
from {{ ref('stg_shop__orders') }} as o
inner join {{ ref('int_order_visits') }} as v on v.order_id = o.order_id
inner join {{ ref('int_sessions') }} as s
    on s.user_pseudo_id = v.user_pseudo_id
    and s.started_us <= o.order_us
    and s.started_us >= o.order_us - {{ days_us(var('lookback_days')) }}
