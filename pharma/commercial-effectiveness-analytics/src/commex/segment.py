"""Customer segmentation: potential x adoption, and how current calls compare with the segment call plan."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import CALL_PLAN

# rows: potential tier, columns: adoption tier -> segment
MATRIX = {("High", "Low"): "A", ("High", "Mid"): "A", ("High", "High"): "B",
          ("Mid", "Low"): "B", ("Mid", "Mid"): "B", ("Mid", "High"): "C",
          ("Low", "Low"): "D", ("Low", "Mid"): "C", ("Low", "High"): "C"}


def segment(hcp: pd.DataFrame) -> pd.DataFrame:
    """Potential tier from patients per quarter ranked within specialty (top 20% High, next 30% Mid);
    adoption tier from the rep-assessed adoption ladder (1-2 Low, 3 Mid, 4-5 High)."""
    h = hcp.copy()
    pct = h.groupby("specialty").patients_per_quarter.rank(pct=True)
    h["potential_tier"] = np.select([pct > 0.8, pct > 0.5], ["High", "Mid"], "Low")
    h["adoption_tier"] = np.select([h.adoption_ladder >= 4, h.adoption_ladder == 3], ["High", "Mid"], "Low")
    h["segment"] = [MATRIX[(p, a)] for p, a in zip(h.potential_tier, h.adoption_tier)]
    h["planned_calls_year"] = h.segment.map(CALL_PLAN)
    return h


def call_allocation(seg: pd.DataFrame, calls: pd.DataFrame, months: int = 12) -> pd.DataFrame:
    """Actual calls in the last `months` months by segment, against the plan."""
    last = calls.day.max()
    recent = calls[calls.day > last - pd.DateOffset(months=months)]
    actual = recent.groupby("hcp_id").size()
    s = seg.assign(actual_calls=seg.hcp_id.map(actual).fillna(0))
    out = s.groupby("segment").agg(hcps=("hcp_id", "count"), patients=("patients_per_quarter", "sum"), planned_calls=("planned_calls_year", "sum"),
                                   actual_calls=("actual_calls", "sum"), reached=("actual_calls", lambda x: int((x > 0).sum())))
    out["share_of_patients"] = out.patients / out.patients.sum()
    out["share_of_calls_actual"] = out.actual_calls / out.actual_calls.sum()
    out["share_of_calls_plan"] = out.planned_calls / out.planned_calls.sum()
    out["reach"] = out.reached / out.hcps
    out["calls_per_hcp_actual"] = out.actual_calls / out.hcps
    return out.reset_index()
