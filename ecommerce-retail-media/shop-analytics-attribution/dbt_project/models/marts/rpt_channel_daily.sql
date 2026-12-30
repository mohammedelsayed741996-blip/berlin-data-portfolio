{{ config(
    partition_by=by_day('report_date'),
    cluster_by=cluster(['channel'])
) }}
-- Dashboard table: one row per day and channel.
with visits as (
    select session_date as report_date, channel, count(*) as sessions, sum(purchased) as sessions_with_order
    from {{ ref('int_sessions') }} group by session_date, channel
),

credit as (
    select order_date as report_date, channel,
        {% for m in ['first_click', 'last_click', 'last_non_direct', 'linear', 'time_decay', 'position_based'] %}
        sum(case when model = '{{ m }}' then revenue_net_kept else 0 end) as revenue_{{ m }}{{ ',' if not loop.last }}
        {% endfor %}
    from {{ ref('fct_attribution') }} group by order_date, channel
),

spend as (
    select spend_date as report_date, channel, sum(spend_eur) as spend_eur
    from {{ source('shop', 'ad_spend') }} group by spend_date, channel
),

days as (
    select report_date, channel from visits
    union distinct select report_date, channel from credit
    union distinct select report_date, channel from spend
)

select d.report_date, d.channel,
    coalesce(v.sessions, 0) as sessions,
    coalesce(v.sessions_with_order, 0) as sessions_with_order,
    coalesce(s.spend_eur, 0) as spend_eur,
    {% for m in ['first_click', 'last_click', 'last_non_direct', 'linear', 'time_decay', 'position_based'] %}
    coalesce(c.revenue_{{ m }}, 0) as revenue_{{ m }}{{ ',' if not loop.last }}
    {% endfor %}
from days as d
left join visits as v on v.report_date = d.report_date and v.channel = d.channel
left join credit as c on c.report_date = d.report_date and c.channel = d.channel
left join spend as s on s.report_date = d.report_date and s.channel = d.channel
