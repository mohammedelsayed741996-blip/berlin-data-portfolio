-- Which visit did each tracked order happen in? One row per order, first purchase event wins.
select transaction_id as order_id, user_pseudo_id, session_key, event_us, raw_session_key, is_payment_return
from (
    select *, row_number() over (partition by transaction_id order by event_us) as rn
    from {{ ref('int_events_sessionised') }}
    where event_name = 'purchase' and transaction_id is not null
) as x
where rn = 1
