-- An empty or half-loaded warehouse would pass most other tests.
select o.order_date
from (select distinct order_date from {{ ref('stg_shop__orders') }}) as o
left join (select event_date, count(*) as n from {{ ref('stg_ga4__events') }} group by event_date) as e
    on e.event_date = o.order_date
where coalesce(e.n, 0) = 0
