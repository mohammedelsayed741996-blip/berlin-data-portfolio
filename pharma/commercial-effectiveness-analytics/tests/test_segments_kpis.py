import pandas as pd

from commex import kpi as K, segment as S
from commex.config import CALL_PLAN


def test_no_identifying_fields_in_hcp_master(data):
    cols = {c.lower() for c in data["hcp"].columns}
    assert not cols & {"name", "first_name", "last_name", "email", "phone", "address", "street"}
    assert data["hcp"].hcp_id.str.fullmatch(r"H\d{6}").all()


def test_segmentation_matrix(seg):
    assert set(seg.segment) == {"A", "B", "C", "D"}
    hi = seg[seg.potential_tier == "High"]
    assert (hi.segment.isin(["A", "B"])).all()
    assert (seg[seg.segment == "D"].potential_tier == "Low").all()
    for spec, g in seg.groupby("specialty"):
        assert abs((g.potential_tier == "High").mean() - 0.2) < 0.02
    assert (seg.planned_calls_year == seg.segment.map(CALL_PLAN)).all()


def test_call_allocation_shows_the_planted_habit(data, seg):
    al = S.call_allocation(seg, data["calls"]).set_index("segment")
    assert abs(al.share_of_calls_actual.sum() - 1) < 1e-9
    assert al.share_of_calls_actual["D"] > 0.10                               # D gets calls although its plan is zero
    assert al.calls_per_hcp_actual["A"] < 1.3 * al.calls_per_hcp_actual["D"]   # A is barely favoured


def test_sql_views(data, seg):
    con = K.connect(data, seg)
    sc = K.scorecard(con)
    assert len(sc) == 24 and sc.territory_id.is_unique
    assert sc.ab_reach.between(0, 1).all() and sc.share_l12m.between(0, 1).all()
    tm = K.q(con, "SELECT SUM(velorin_units) v FROM v_territory_month").v[0]
    assert tm == data["sales"].velorin_units.sum()
    calls_12m = K.q(con, "SELECT SUM(calls) c FROM v_territory_activity").c[0]
    last = data["calls"].day.max()
    assert calls_12m == (data["calls"].day > last - pd.DateOffset(months=12)).sum()
