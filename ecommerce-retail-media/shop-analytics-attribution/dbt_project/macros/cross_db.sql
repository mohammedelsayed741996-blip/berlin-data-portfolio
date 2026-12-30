{# BigQuery is the target warehouse. DuckDB versions keep local runs and CI free of charge. #}

{% macro event_param(key, type) %}{{ return(adapter.dispatch('event_param', 'shop_analytics')(key, type)) }}{% endmacro %}
{% macro bigquery__event_param(key, type) -%}
(select p.value.{{ type }}_value from unnest(event_params) as p where p.key = '{{ key }}' limit 1)
{%- endmacro %}
{% macro duckdb__event_param(key, type) -%}
[p for p in event_params if p.key = '{{ key }}'][1].value.{{ type }}_value
{%- endmacro %}

{% macro parse_yyyymmdd(col) %}{{ return(adapter.dispatch('parse_yyyymmdd', 'shop_analytics')(col)) }}{% endmacro %}
{% macro bigquery__parse_yyyymmdd(col) %}parse_date('%Y%m%d', {{ col }}){% endmacro %}
{% macro duckdb__parse_yyyymmdd(col) %}cast(strptime({{ col }}, '%Y%m%d') as date){% endmacro %}

{% macro micros_to_timestamp(col) %}{{ return(adapter.dispatch('micros_to_timestamp', 'shop_analytics')(col)) }}{% endmacro %}
{% macro bigquery__micros_to_timestamp(col) %}timestamp_micros({{ col }}){% endmacro %}
{% macro duckdb__micros_to_timestamp(col) %}make_timestamp({{ col }}){% endmacro %}

{# In BigQuery the export is one table per day, so the date filter must hit _table_suffix. #}
{% macro day_filter(from_day, to_day) %}{{ return(adapter.dispatch('day_filter', 'shop_analytics')(from_day, to_day)) }}{% endmacro %}
{% macro bigquery__day_filter(from_day, to_day) %}_table_suffix between '{{ from_day }}' and '{{ to_day }}'{% endmacro %}
{% macro duckdb__day_filter(from_day, to_day) %}event_date between '{{ from_day }}' and '{{ to_day }}'{% endmacro %}

{# Delete and rewrite whole days: insert_overwrite in BigQuery, delete+insert in DuckDB. #}
{% macro rewrite_days_strategy() %}{{ return('insert_overwrite' if target.type == 'bigquery' else 'delete+insert') }}{% endmacro %}

{# First day an incremental run has to read again, as a literal so BigQuery can prune. #}
{% macro first_day_to_read() %}
  {% if is_incremental() and execute %}
    {% set last = run_query('select max(event_date) from ' ~ this).columns[0].values()[0] %}
    {% if last %}
      {% set d = modules.datetime.date.fromisoformat(last | string) - modules.datetime.timedelta(days=var('late_days')) %}
      {{ return(d.strftime('%Y%m%d')) }}
    {% endif %}
  {% endif %}
  {{ return(var('start_date') | replace('-', '')) }}
{% endmacro %}

{% macro days_us(n) %}{{ n }} * 86400000000{% endmacro %}

{# Partitioning and clustering apply to BigQuery; DuckDB ignores them. #}
{% macro by_day(column) %}{{ return({'field': column, 'data_type': 'date'} if target.type == 'bigquery' else none) }}{% endmacro %}
{% macro cluster(columns) %}{{ return(columns if target.type == 'bigquery' else none) }}{% endmacro %}
