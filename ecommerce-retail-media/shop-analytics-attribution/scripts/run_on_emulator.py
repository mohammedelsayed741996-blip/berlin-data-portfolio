"""Build the dbt project with BigQuery SQL on the open-source BigQuery emulator.

The emulator (github.com/goccy/bigquery-emulator) parses queries with ZetaSQL, Google's own
SQL analyser, so this run checks the BigQuery side of every model without a cloud account.
A small shop is enough here. The results are compared with a DuckDB build of the same data.
The emulator has no multi-statement scripts, so the daily incremental run is tested on DuckDB only.

    bigquery-emulator --project=shop --port=9050 &
    PYTHONPATH=src python scripts/run_on_emulator.py
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import duckdb

from shop_analytics.simulate import simulate
from shop_analytics.warehouse import dbt, load

HOST = os.environ.get("BIGQUERY_EMULATOR_HOST", "http://localhost:9050")
API = f"{HOST}/bigquery/v2/projects/shop"
for key in ("NO_PROXY", "no_proxy"):
    os.environ[key] = ",".join(filter(None, [os.environ.get(key), "localhost", "127.0.0.1"]))


def add_destination(data: bytes) -> bytes:
    """Real BigQuery names a destination table in every query job, and the client needs it."""
    try:
        job = json.loads(data)
        q = job["configuration"]["query"]
        t = re.search(r"create or replace (?:table|view) `(\w+)`\.`(\w+)`\.`(\w+)`", q["query"])
    except (ValueError, KeyError, TypeError):
        return data
    if q.get("destinationTable"):
        return data
    parts = t.groups() if t else ("shop", "shop_analytics", "query_result")
    q["destinationTable"] = dict(zip(("projectId", "datasetId", "tableId"), parts))
    return json.dumps(job).encode()


class Relay(BaseHTTPRequestHandler):
    """Pass dbt's requests to the emulator and fill in what it leaves out."""

    def _forward(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
        if self.command == "GET" and self.path.split("?")[0].endswith("/routines"):
            return self._reply(200, b'{"routines": []}')
        if body:  # the emulator cuts _table_suffix wrongly when each name part has its own backticks
            body = body.replace(b"`shop`.`analytics_ga4`.`events_*`", b"`shop.analytics_ga4.events_*`")
        headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "accept-encoding")}
        req = urllib.request.Request(HOST + self.path, body, headers, method=self.command)
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                self._reply(r.status, add_destination(r.read()))
        except urllib.error.HTTPError as err:
            self._reply(err.code, err.read())

    def _reply(self, status: int, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _forward

    def log_message(self, *args) -> None:
        pass


def call(path: str, body: dict) -> dict:
    req = urllib.request.Request(API + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        raise RuntimeError(err.read().decode()[-600:]) from None


def query(sql: str) -> list[list]:
    out = call("/queries", {"query": sql, "useLegacySql": False})
    if not out.get("jobComplete", True) or "error" in out:
        raise RuntimeError(str(out)[:500])
    return [[c["v"] for c in row["f"]] for row in out.get("rows", [])]


def literal(v, kind: str) -> str:
    if v is None:
        return f"cast(null as {kind})"
    if kind == "string":
        return json.dumps(v)
    if kind == "date":
        return f"date '{v}'"
    if kind == "bool":
        return str(bool(v)).lower()
    return f"cast({v} as {kind})"


def event_struct(e: dict) -> str:
    s, i, f = "string", "int64", "float64"
    params = ", ".join(
        f"struct({literal(p['key'], s)} as key, struct({literal(p['value']['string_value'], s)} as string_value, "
        f"{literal(p['value']['int_value'], i)} as int_value, {literal(p['value']['double_value'], f)} as double_value) as value)"
        for p in e["event_params"])
    src = e["collected_traffic_source"]
    items = ", ".join(f"struct({literal(x['item_id'], s)} as item_id)" for x in e["items"])
    return (f"struct({literal(e['event_date'], s)} as event_date, {literal(e['event_timestamp'], i)} as event_timestamp, "
            f"{literal(e['event_name'], s)} as event_name, [{params}] as event_params, "
            f"{literal(e['user_pseudo_id'], s)} as user_pseudo_id, "
            f"struct({literal(e['privacy_info']['analytics_storage'], s)} as analytics_storage) as privacy_info, "
            f"struct({literal(e['device']['category'], s)} as category) as device, "
            f"struct({', '.join(f'{literal(src[k], s)} as {k}' for k in src)}) as collected_traffic_source, "
            f"struct({literal(e['ecommerce']['transaction_id'], s)} as transaction_id) as ecommerce, "
            f"array<struct<item_id string>>[{items}] as items)")


KINDS = {"VARCHAR": "string", "DATE": "date", "BOOLEAN": "bool", "BIGINT": "int64", "INTEGER": "int64", "DOUBLE": "float64"}


def create(table: str, cols: list[str], rows: list[str], size: int = 40) -> None:
    for i in range(0, len(rows), size):
        verb = f"insert into {table} ({', '.join(cols)})" if i else f"create table {table} as"
        query(f"{verb} select * from unnest([{', '.join(rows[i:i + size])}])")


def copy_raw_layer(con) -> None:
    for name in ("analytics_ga4", "shop_backend", "shop_analytics"):
        call("/datasets", {"datasetReference": {"projectId": "shop", "datasetId": name}})
    for (day,) in con.execute("select distinct event_date from analytics_ga4.events order by 1").fetchall():
        rel = con.execute("select * from analytics_ga4.events where event_date = ?", [day])
        cols = [d[0] for d in rel.description]
        create(f"analytics_ga4.events_{day}", cols, [event_struct(dict(zip(cols, r))) for r in rel.fetchall()])
    for name in ("orders", "order_items", "products", "ad_spend", "rm_campaigns", "rm_ad_server"):
        rel = con.execute(f"select * from shop_backend.{name}")
        cols = [(d[0], KINDS[str(d[1])]) for d in rel.description]
        create(f"shop_backend.{name}", [c for c, _ in cols], ["struct(" + ", ".join(f"{literal(v, k)} as {c}" for v, (c, k) in zip(r, cols)) + ")"
                                        for r in rel.fetchall()])


def copy_seeds(con) -> None:
    """The emulator has no load jobs, which dbt needs for seeds, so they are created here."""
    for name in ("channel_mapping", "payment_referrers"):
        rel = con.execute(f"select * from {name}")
        cols = [d[0] for d in rel.description]
        create(f"shop_analytics.{name}", cols, ["struct(" + ", ".join(f"{literal(v, 'string')} as {c}" for v, c in zip(r, cols)) + ")"
                                                for r in rel.fetchall()])


CHECKS = {
    "events": "select count(*), 0 from {p}stg_ga4__events",
    "visits": "select count(*), sum(events) from {p}int_sessions",
    "attribution": "select count(*), round(sum(revenue_net_kept), 2) from {p}fct_attribution",
    **{f"revenue {m}": "select count(*), round(sum(revenue_net_kept), 2) from {p}fct_attribution where channel = 'Paid Social' and model = '" + m + "'"
       for m in ("first_click", "last_non_direct", "time_decay", "position_based")},
    "partner report": "select sum(orders), round(sum(sales_net), 2) from {p}rpt_retail_media_daily",
    "tracking health": "select sum(duplicate_purchase_events), sum(payment_return_sessions) from {p}rpt_tracking_health_daily",
}


def main() -> None:
    db = Path("workdir/emulator.duckdb")
    db.parent.mkdir(exist_ok=True)
    db.unlink(missing_ok=True)
    load(simulate(users=150, boost=2.5), db)
    dbt("build", db=db)
    con = duckdb.connect(str(db), read_only=True)
    copy_raw_layer(con)
    copy_seeds(con)
    query("create table shop_analytics.query_result (x int64)")   # stands in for BigQuery's result tables
    relay = ThreadingHTTPServer(("127.0.0.1", 9051), Relay)
    threading.Thread(target=relay.serve_forever, daemon=True).start()
    log = dbt("build", "--exclude", "resource_type:seed", "--full-refresh", db=db, target="emulator")
    print(re.sub(r"\x1b\[[0-9;]*m", "", log).strip().splitlines()[-1])
    bad = 0
    for name, sql in CHECKS.items():
        a = [float(x) for x in con.execute(sql.format(p="")).fetchone()]
        b = [float(x) for x in query(sql.format(p="shop_analytics."))[0]]
        same = all(abs(x - y) < 0.02 for x, y in zip(a, b))
        bad += not same
        print(f"{'same' if same else 'DIFFERENT':<10}{name:<26}DuckDB {a}  BigQuery SQL {b}")
    if bad:
        raise SystemExit(f"{bad} checks differ")


if __name__ == "__main__":
    main()
