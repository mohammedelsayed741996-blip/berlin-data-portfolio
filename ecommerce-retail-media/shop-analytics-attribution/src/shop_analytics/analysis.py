"""Markov attribution, comparison with the simulated truth, and scan size estimates."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from . import config as C

MODELS = ["first_click", "last_click", "last_non_direct", "linear", "time_decay", "position_based"]


def connect(db: Path) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db), read_only=True)


def channel_paths(con) -> pd.DataFrame:
    """Channel path per November order, plus the visits of shoppers who never ordered."""
    return con.execute(f"""
        select t.order_id as id, list(t.channel order by t.position) as path, any_value(o.revenue_net_kept) as revenue, true as converted
        from int_touchpoints t join stg_shop__orders o using (order_id)
        where o.order_date >= date '{C.REPORT_START}' group by 1
        union all
        select s.user_pseudo_id, list(s.channel order by s.started_us, s.session_key), 0, false
        from int_sessions s
        where s.user_pseudo_id not in (select user_pseudo_id from int_order_visits)
        group by 1 order by 1""").df()


def markov_credit(paths: pd.DataFrame) -> pd.Series:
    """First-order Markov chain: credit follows the conversions lost when a channel is removed."""
    counts: dict = defaultdict(float)
    for path, conv in zip(paths.path, paths.converted):
        steps = ["start", *path, "order" if conv else "exit"]
        for a, b in zip(steps, steps[1:]):
            counts[a, b] += 1
    chans = sorted({a for a, _ in counts} - {"start"})
    states = ["start", *chans]
    idx = {s: i for i, s in enumerate(states)}
    q, r = np.zeros((len(states),) * 2), np.zeros(len(states))
    for (a, b), n in counts.items():
        if b == "order":
            r[idx[a]] += n
        elif b != "exit":
            q[idx[a], idx[b]] += n
    total = np.array([sum(n for (a, _), n in counts.items() if a == s) for s in states])
    q, r = q / total[:, None], r / total

    def rate(skip=None):
        qq = q.copy()
        if skip is not None:
            qq[:, skip] = 0
        return np.linalg.solve(np.eye(len(states)) - qq, r)[0]

    base = rate()
    effect = pd.Series({c: 1 - rate(idx[c]) / base for c in chans})
    return effect / effect.sum() * paths.revenue.sum()


def compare_with_truth(con, truth: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Credited revenue per model next to the revenue each paid channel really caused (November)."""
    cols = ", ".join(f"sum(revenue_{m}) as {m}" for m in MODELS)
    t = con.execute(f"""select channel, sum(spend_eur) as spend, {cols} from rpt_channel_daily
        where report_date >= date '{C.REPORT_START}' group by 1 order by 1""").df().set_index("channel")
    t["markov"] = markov_credit(channel_paths(con))
    t["truth"] = truth.set_index("channel").true_incremental_revenue
    paid = t.loc[C.PAID]
    share = paid[MODELS + ["markov", "truth"]].div(paid[MODELS + ["markov", "truth"]].sum())
    error = share.drop(columns="truth").sub(share.truth, axis=0).abs().sum() / 2
    return t, pd.DataFrame({"share_of_credit_misplaced": error}).sort_values("share_of_credit_misplaced")


def payment_page_effect(con) -> pd.DataFrame:
    """Last-click revenue by source with and without the payment return repair (November)."""
    return con.execute(f"""
        select case when v.is_payment_return then 'Payment pages' else s.channel end as channel_before_repair,
            count(*) as orders, round(sum(o.revenue_net_kept)) as revenue_net_kept
        from int_order_visits v join int_sessions s using (session_key) join stg_shop__orders o using (order_id)
        where o.order_date >= date '{C.REPORT_START}' group by 1 order by 3 desc""").df()


SIZE = {"INTEGER": 8, "BIGINT": 8, "HUGEINT": 8, "DOUBLE": 8, "DATE": 8, "TIMESTAMP": 8, "BOOLEAN": 1}


def scan_estimate(con) -> pd.DataFrame:
    """Logical bytes BigQuery would read for one question: November sessions and revenue by channel.

    Uses the documented size per data type (string = 2 bytes + UTF-8 length, INT64, FLOAT64 and
    DATE = 8, BOOL = 1). On-demand queries are billed on the referenced columns of the partitions
    they touch. Clustering can lower the figure further and is not included.
    """
    def text(c):
        return f"sum(case when {c} is null then 0 else 2 + strlen({c}) end)"

    raw = f"""select {text('event_date')} + 8 * count(*) + {text('event_name')} + {text('user_pseudo_id')}
        + {text('collected_traffic_source.manual_source')} + {text('collected_traffic_source.manual_medium')}
        + {text('collected_traffic_source.manual_campaign_name')} + {text('ecommerce.transaction_id')}
        + sum(list_sum([2 + strlen(p.key) + 8 * (p.value.int_value is not null)::int for p in event_params]))
        from analytics_ga4.events"""
    nov = C.REPORT_START.strftime("%Y%m%d")

    def table(name, columns, where):
        types = dict(con.execute(f"select column_name, data_type from duckdb_columns() where table_name = '{name}'").fetchall())
        parts = [text(c) if types[c] == "VARCHAR" else f"{SIZE.get(types[c].split('(')[0], 8)} * count({c})" for c in columns]
        return f"select {' + '.join(parts)} from {name} {where}"

    queries = {
        "Raw GA4 export, no date filter": raw,
        "Raw GA4 export, November only": raw + f" where event_date >= '{nov}'",
        "stg_ga4__events, partition filter": table("stg_ga4__events", ["event_date", "event_us", "event_name", "user_pseudo_id",
            "ga_session_id", "source", "medium", "campaign", "transaction_id"], f"where event_date >= date '{C.REPORT_START}'"),
        "rpt_channel_daily": table("rpt_channel_daily", ["report_date", "channel", "sessions", "revenue_last_non_direct"],
                                   f"where report_date >= date '{C.REPORT_START}'"),
    }
    out = pd.DataFrame([(k, float(con.execute(s).fetchone()[0])) for k, s in queries.items()], columns=["query", "bytes"])
    out["mb"] = out.bytes / 1e6
    out["vs_first"] = out.bytes / out.bytes[0]
    return out
