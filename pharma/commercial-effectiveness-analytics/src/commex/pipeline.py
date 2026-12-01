"""Run everything: data -> segmentation -> KPIs -> territory alignment -> response -> LLM evaluation -> reports.

    PYTHONPATH=src python -m commex.pipeline [--regenerate]
"""

from __future__ import annotations

import argparse
import json

import pandas as pd

from . import generate as G, kpi as K, llm as L, response as R, segment as S, territory as T
from .config import MODEL, OUTPUTS, RAW, REP_CAPACITY_CALLS


def run(regenerate: bool = False, reports: bool = True) -> dict:
    if regenerate or not (RAW / "hcp_master.csv").exists():
        G.write()
    d = G.load()
    seg = S.segment(d["hcp"])
    alloc = S.call_allocation(seg, d["calls"])
    con = K.connect(d, seg)
    scorecard = K.scorecard(con)

    wl = T.workload(d["bricks"], seg)
    a0 = d["bricks"].set_index("brick_id").territory_id
    a1, moves = T.optimise(d["bricks"], d["territories"], wl)
    before = T.summary(d["bricks"], a0, wl, d["territories"], REP_CAPACITY_CALLS)
    after = T.summary(d["bricks"], a1, wl, d["territories"], REP_CAPACITY_CALLS)
    cmp_ = T.compare(before, after)
    hc = T.headcount(after, REP_CAPACITY_CALLS)
    moved_hcps = int(seg.brick_id.isin(set(a1.index[a1 != a0])).sum())
    # how much disruption buys how much balance: rerun with looser tolerances
    options = []
    for tol in (0.05, 0.10, 0.20, 0.30):
        a_t, m_t = T.optimise(d["bricks"], d["territories"], wl, tolerance=tol)
        s_t = T.summary(d["bricks"], a_t, wl, d["territories"], REP_CAPACITY_CALLS)
        within = s_t.groupby("region").workload.transform(lambda x: (x / x.mean() - 1).abs()).max()
        options.append({"tolerance": tol, "bricks_moved": int((a_t != a0).sum()),
                        "hcps_changing_rep": int(seg.brick_id.isin(set(a_t.index[a_t != a0])).sum()),
                        "max_deviation_in_region": round(float(within), 3), "mean_km": round(float(s_t.mean_km.mean()), 1)})
    options = pd.DataFrame(options)

    p = R.panel(d["sales"], d["calls"], d["hcp"])
    fit = R.fit(p)
    mv = R.marginal_value(p, fit["fe_beta"])

    clean, messy = L.evaluate(L.baseline_extractor), L.evaluate(L.baseline_extractor, L.eval_set(messy=True))

    result = {
        "segments": seg.segment.value_counts().sort_index().to_dict(),
        "call_allocation": alloc.round(3).to_dict("records"),
        "territory": {k: round(v, 3) for k, v in cmp_.items()} | {"bricks_moved": int((a1 != a0).sum()), "hcps_changing_rep": moved_hcps,
                                                                 "headcount": hc.round(2).to_dict("records"), "options": options.to_dict("records")},
        "response": {k: (round(v, 5) if isinstance(v, float) else v) for k, v in fit.items()},
        "value_per_extra_call_median_eur": round(float(mv.value_per_extra_call.median()), 0),
        "llm_baseline": {"clean_notes": clean, "messy_notes": messy},
        "kpi_last12m": {"share": round(float(scorecard.units_l12m.sum() / (scorecard.units_l12m / scorecard.share_l12m).sum()), 4),
                        "growth": round(float(scorecard.units_l12m.sum() / scorecard.units_p12m.sum() - 1), 4)},
    }
    if reports:
        from . import reporting as RP
        OUTPUTS.mkdir(exist_ok=True)
        MODEL.mkdir(parents=True, exist_ok=True)
        seg.drop(columns=["accepts_f2f"]).to_csv(MODEL / "hcp_segmented.csv", index=False)
        d["bricks"].assign(territory_id_new=d["bricks"].brick_id.map(a1)).to_csv(MODEL / "bricks_aligned.csv", index=False)
        scorecard.to_csv(OUTPUTS / "territory_scorecard.csv", index=False)
        alloc.to_csv(OUTPUTS / "call_allocation.csv", index=False)
        pd.DataFrame(moves).to_csv(OUTPUTS / "brick_moves.csv", index=False)
        hc.to_csv(OUTPUTS / "headcount_by_region.csv", index=False)
        options.to_csv(OUTPUTS / "alignment_options.csv", index=False)
        mv.to_csv(OUTPUTS / "value_of_extra_call.csv", index=False)
        (OUTPUTS / "results.json").write_text(json.dumps(result, indent=2, default=str))
        ctx = dict(d=d, seg=seg, alloc=alloc, scorecard=scorecard, terr_before=before, terr_after=after, terr_compare=cmp_, moves=moves,
                   bricks_moved=int((a1 != a0).sum()), headcount=hc, options=options, panel=p, fit=fit, mv=mv, llm_clean=clean, llm_messy=messy, result=result)
        RP.figures(ctx)
        RP.excel(ctx)
        RP.deck(ctx)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--regenerate", action="store_true")
    print(json.dumps(run(ap.parse_args().regenerate), indent=2, default=str))
