"""Promotional response: how much do calls move Velorin's market share in a brick?

Sales are only known per brick and month, so the analysis runs on a brick-month panel:
  share ~ log(1 + calls per HCP in the last three months) + brick effects + month effects.
Brick effects absorb everything stable about a brick (local adoption, competitor strength); month effects absorb
the market-wide trend. What is left is how share moves when a brick gets more or fewer calls than usual.
This is still observational: in real data, managers send more calls where they expect growth, so the estimate
should be checked with a test (for example, a planned change in call frequency in matched bricks).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def panel(sales: pd.DataFrame, calls: pd.DataFrame, hcp: pd.DataFrame) -> pd.DataFrame:
    s = sales.copy()
    s["month"] = pd.to_datetime(s.month)
    s = s[s.market_units > 0].copy()                 # bricks without any prescriber have no market
    s["share"] = s.velorin_units / s.market_units
    c = calls.assign(month=calls.day.dt.to_period("M").dt.to_timestamp()).merge(hcp[["hcp_id", "brick_id"]], on="hcp_id")
    cm = c.groupby(["brick_id", "month"]).size().rename("calls").reset_index()
    s = s.merge(cm, on=["brick_id", "month"], how="left").fillna({"calls": 0}).sort_values(["brick_id", "month"])
    s["calls_3m"] = s.groupby("brick_id").calls.transform(lambda x: x.rolling(3, min_periods=1).sum())
    s["hcps"] = s.brick_id.map(hcp.groupby("brick_id").size()).fillna(1)
    s["intensity"] = s.calls_3m / s.hcps
    s["x"] = np.log1p(s.intensity)
    return s


def fit(p: pd.DataFrame) -> dict:
    """Pooled OLS (no controls) and two-way fixed effects estimates of the share response, with a cluster-robust SE."""
    X = np.column_stack([np.ones(len(p)), p.x])
    pooled = np.linalg.lstsq(X, p.share, rcond=None)[0][1]
    d = p[["brick_id", "month", "x", "share"]].copy()
    for col in ("x", "share"):          # two-way within transformation (balanced panel)
        d[col] = d[col] - d.groupby("brick_id")[col].transform("mean") - d.groupby("month")[col].transform("mean") + d[col].mean()
    beta = float((d.x * d.share).sum() / (d.x ** 2).sum())
    resid = d.share - beta * d.x
    g = (d.x * resid).groupby(d.brick_id).sum()
    se = float(np.sqrt((g ** 2).sum()) / (d.x ** 2).sum())
    return {"pooled_beta": float(pooled), "fe_beta": beta, "fe_se": se, "observations": len(p), "bricks": p.brick_id.nunique()}


def marginal_value(p: pd.DataFrame, beta: float, net_price_eur: float = 95.0) -> pd.DataFrame:
    """Value of one extra call per HCP per quarter, by brick, at today's intensity (diminishing returns)."""
    last = p[p.month == p.month.max()].copy()
    # d share / d intensity = beta / (1 + intensity); one more call per HCP per quarter
    last["share_gain_pts"] = beta / (1 + last.intensity) * 100
    last["extra_units_per_month"] = last.share_gain_pts / 100 * last.market_units
    last["value_eur_per_year"] = last.extra_units_per_month * 12 * net_price_eur
    last["extra_calls_per_year"] = last.hcps * 4
    last["value_per_extra_call"] = last.value_eur_per_year / last.extra_calls_per_year
    return last[["brick_id", "market_units", "intensity", "share", "share_gain_pts", "value_per_extra_call"]].sort_values("value_per_extra_call", ascending=False)
