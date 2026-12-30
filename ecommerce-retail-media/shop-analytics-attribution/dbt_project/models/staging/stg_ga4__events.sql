{{ config(
    materialized='incremental',
    incremental_strategy=rewrite_days_strategy(),
    unique_key='event_date' if target.type != 'bigquery' else none,
    partition_by=by_day('event_date'),
    cluster_by=cluster(['event_name', 'user_pseudo_id'])
) }}

-- One flat row per GA4 event. Late events change the last two daily tables,
-- so each run rewrites those days as a whole.
select
    {{ parse_yyyymmdd('event_date') }} as event_date,
    event_timestamp as event_us,
    event_name,
    user_pseudo_id,
    {{ event_param('ga_session_id', 'int') }} as ga_session_id,
    privacy_info.analytics_storage = 'Yes' as has_consent,
    coalesce({{ event_param('traffic_type', 'string') }}, 'external') = 'internal' as is_internal,
    device.category as device_category,
    lower(trim(collected_traffic_source.manual_source)) as source,
    lower(trim(collected_traffic_source.manual_medium)) as medium,
    lower(trim(collected_traffic_source.manual_campaign_name)) as campaign,
    collected_traffic_source.manual_medium as medium_as_tagged,
    ecommerce.transaction_id as transaction_id,
    {{ event_param('value', 'double') }} as purchase_value,
    {{ event_param('promotion_id', 'string') }} as promotion_id
from {{ source('ga4', 'events') }}
where {{ day_filter(first_day_to_read(), var('end_date') | replace('-', '')) }}
