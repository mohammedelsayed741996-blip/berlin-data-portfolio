"""Load the data into SQLite and run the KPI views in sql/views.sql."""

from __future__ import annotations

import sqlite3

import pandas as pd

from .config import ROOT


def connect(d: dict, seg: pd.DataFrame, path: str = ":memory:") -> sqlite3.Connection:
    con = sqlite3.connect(path)
    d["bricks"].to_sql("bricks", con, index=False, if_exists="replace")
    d["sales"].to_sql("brick_sales", con, index=False, if_exists="replace")
    seg.drop(columns=["accepts_f2f"]).to_sql("hcp_segmented", con, index=False, if_exists="replace")
    d["calls"].assign(day=d["calls"].day.dt.strftime("%Y-%m-%d")).to_sql("calls", con, index=False, if_exists="replace")
    con.executescript((ROOT / "sql" / "views.sql").read_text())
    return con


def q(con, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(sql, con)


def scorecard(con) -> pd.DataFrame:
    g = q(con, "SELECT * FROM v_territory_growth")
    a = q(con, "SELECT * FROM v_territory_activity")
    return g.merge(a, on="territory_id").sort_values(["region", "growth_rank_in_region"])
