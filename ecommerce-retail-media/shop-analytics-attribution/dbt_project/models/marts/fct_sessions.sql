{{ config(
    partition_by=by_day('session_date'),
    cluster_by=cluster(['channel'])
) }}
select * from {{ ref('int_sessions') }}
