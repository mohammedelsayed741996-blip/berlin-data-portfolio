"""Load the simulated shop into DuckDB in the nested shape of the GA4 BigQuery export."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import duckdb

from . import config as C
from .simulate import Shop

RAW_EVENTS = """
    select strftime(date '{start}' + cast(e.day as integer), '%Y%m%d') as event_date,
        e.ts as event_timestamp,
        e.event_name,
        [x for x in [
            case when e.sid <> 0 then {{'key': 'ga_session_id', 'value': {{'string_value': null::varchar, 'int_value': e.sid::bigint, 'double_value': null::double}}}} end,
            {{'key': 'page_location', 'value': {{'string_value': 'https://shop.example/' || e.event_name, 'int_value': null::bigint, 'double_value': null::double}}}},
            case when e.internal then {{'key': 'traffic_type', 'value': {{'string_value': 'internal', 'int_value': null::bigint, 'double_value': null::double}}}} end,
            case when e.value is not null and not isnan(e.value) then {{'key': 'value', 'value': {{'string_value': null::varchar, 'int_value': null::bigint, 'double_value': e.value}}}} end,
            case when e.campaign_id is not null then {{'key': 'promotion_id', 'value': {{'string_value': e.campaign_id, 'int_value': null::bigint, 'double_value': null::double}}}} end
        ] if x is not null] as event_params,
        e.user_pseudo_id,
        {{'analytics_storage': case when e.denied then 'No' else 'Yes' end}} as privacy_info,
        {{'category': e.device}} as device,
        {{'manual_source': e.source, 'manual_medium': e.medium, 'manual_campaign_name': e.campaign}} as collected_traffic_source,
        {{'transaction_id': e.order_id}} as ecommerce,
        coalesce(i.items, []) as items
    from e left join (select event_id, list({{'item_id': product_id}}) as items from ei group by 1) i using (event_id)
    where e.arrival_day <= {upto} and e.day <= {upto}
"""


def load(shop: Shop, path: Path, upto_day: int = C.DAYS + 5) -> None:
    """Write the raw layer as it would look at the end of `upto_day` (0 = 1 October)."""
    con = duckdb.connect(str(path))
    con.execute("create schema if not exists analytics_ga4; create schema if not exists shop_backend")
    con.register("e", shop.events)
    con.register("ei", shop.event_items)
    con.execute("create or replace table analytics_ga4.events as " + RAW_EVENTS.format(start=C.START, upto=upto_day))
    for name in ("orders", "order_items", "products", "ad_spend", "rm_campaigns", "rm_ad_server"):
        con.register("t", getattr(shop, name))
        con.execute(f"create or replace table shop_backend.{name} as select * from t")
        con.unregister("t")
    con.close()


def dbt(*args: str, db: Path, target: str = "duckdb", quiet: bool = True) -> str:
    """Run dbt in the project folder and return its log. Raises when dbt fails."""
    exe = Path(sys.executable).with_name("dbt")
    cmd = [str(exe) if exe.exists() else "dbt", *args, "--profiles-dir", ".", "--target", target]
    env = os.environ | {"SHOP_DB": str(Path(db).resolve()), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    run = subprocess.run(cmd, cwd=C.DBT_DIR, env=env, capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(run.stdout[-4000:] + run.stderr[-2000:])
    if not quiet:
        print(run.stdout)
    return run.stdout
