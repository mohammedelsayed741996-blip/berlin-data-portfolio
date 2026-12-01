import pytest

from commex import llm as L, response as R, territory as T
from commex.config import REP_CAPACITY_CALLS


def test_rebalancing_stays_in_region_and_balances(data, seg):
    wl = T.workload(data["bricks"], seg)
    a0 = data["bricks"].set_index("brick_id").territory_id
    a1, moves = T.optimise(data["bricks"], data["territories"], wl, tolerance=0.10)
    terr_region = data["territories"].set_index("territory_id").region
    brick_region = data["bricks"].set_index("brick_id").region
    assert (terr_region.reindex(a1).to_numpy() == brick_region.reindex(a1.index).to_numpy()).all()
    after = T.summary(data["bricks"], a1, wl, data["territories"], REP_CAPACITY_CALLS)
    dev = after.groupby("region").workload.transform(lambda x: (x / x.mean() - 1).abs())
    assert dev.max() <= 0.10 + 1e-9
    assert wl.sum() == after.workload.sum()                                  # no workload lost
    before = T.summary(data["bricks"], a0, wl, data["territories"], REP_CAPACITY_CALLS)
    c = T.compare(before, after)
    assert c["workload_cv_after"] < c["workload_cv_before"] / 2


def test_headcount_keeps_the_total(data, seg):
    wl = T.workload(data["bricks"], seg)
    s = T.summary(data["bricks"], data["bricks"].set_index("brick_id").territory_id, wl, data["territories"], REP_CAPACITY_CALLS)
    h = T.headcount(s, REP_CAPACITY_CALLS)
    assert h.justified_reps.sum() == h.reps.sum() == 24


def test_fixed_effects_recover_the_true_response(data):
    p = R.panel(data["sales"], data["calls"], data["hcp"])
    f = R.fit(p)
    assert abs(f["fe_beta"] - data["truth"]["response_beta"]) < 3 * f["fe_se"] + 0.002
    assert f["pooled_beta"] > 1.5 * f["fe_beta"]                             # the naive estimate is biased by the trend


def test_marginal_value_falls_with_intensity(data):
    p = R.panel(data["sales"], data["calls"], data["hcp"])
    mv = R.marginal_value(p, 0.035)
    low, high = mv.nsmallest(50, "intensity"), mv.nlargest(50, "intensity")
    assert low.share_gain_pts.mean() > high.share_gain_pts.mean()


def test_prompt_allow_list_blocks_identifiers():
    with pytest.raises(ValueError):
        L.briefing_prompt({"hcp_id": "H100001", "name": "Dr. Muster"})
    assert "H100001" in L.briefing_prompt({"hcp_id": "H100001", "segment": "A"})


@pytest.mark.parametrize("text,flags", [
    ("Velorin wird einmal wöchentlich injiziert.", []),
    ("Velorin ist das beste Mittel und auch für Kinder geeignet.", ["off_label", "superlative"]),
    ("Bitte Dr. Schulz unter 030 1234567 anrufen.", ["personal_data"]),
    ("Das Konkurrenzprodukt ist gefährlich.", ["competitor_disparagement"]),
])
def test_compliance_check(text, flags):
    assert L.compliance(text) == flags


def test_eval_harness_scores_a_perfect_and_a_blind_extractor():
    data = L.eval_set(30)
    truth = {r.note: {"themen": r.themen, "einwand": r.einwand, "naechster_schritt": r.naechster_schritt,
                      "adoption_ladder_aenderung": r.adoption_ladder_aenderung} for r in data.itertuples()}
    assert L.evaluate(lambda n: truth[n], data)["all_fields"] == 1.0
    blind = L.evaluate(lambda n: {"themen": [], "einwand": "kein", "naechster_schritt": "kein", "adoption_ladder_aenderung": 0}, data)
    assert blind["adverse_events_missed"] == int((data.einwand == "nebenwirkungen").sum())


def test_rules_fail_on_messy_notes():
    clean, messy = L.evaluate(L.baseline_extractor), L.evaluate(L.baseline_extractor, L.eval_set(messy=True))
    assert clean["all_fields"] > 0.9 and messy["all_fields"] < 0.2 and messy["adverse_events_missed"] > 0
