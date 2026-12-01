"""Territory alignment: rebalance brick-to-territory assignment so every representative has a fair workload.

Workload of a brick = planned calls for its HCPs (from the segment call plan). The optimiser works inside each
region (representatives do not cross regions). It repeatedly moves a border brick from the most loaded
territory to a neighbouring, lighter one, taking the move that reduces the imbalance most per unit of added
travel, until every territory is within the tolerance or no move helps. Moving few bricks matters: every move
breaks a doctor's relationship with their representative.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

KM_PER_DEG_LAT, KM_PER_DEG_LON = 111.0, 69.0   # at about 51 degrees north


def dist_km(lon1, lat1, lon2, lat2):
    return np.hypot((lon1 - lon2) * KM_PER_DEG_LON, (lat1 - lat2) * KM_PER_DEG_LAT)


def workload(bricks: pd.DataFrame, seg: pd.DataFrame) -> pd.Series:
    return seg.groupby("brick_id").planned_calls_year.sum().reindex(bricks.brick_id).fillna(0)


def summary(bricks: pd.DataFrame, assign: pd.Series, wl: pd.Series, terr: pd.DataFrame, capacity: float) -> pd.DataFrame:
    b = bricks.set_index("brick_id").assign(territory_id=assign, workload=wl)
    t = terr.set_index("territory_id")
    b["km"] = dist_km(b.lon, b.lat, t.base_lon.reindex(b.territory_id).to_numpy(), t.base_lat.reindex(b.territory_id).to_numpy())
    s = b.groupby("territory_id").agg(region=("region", "first"), bricks=("lon", "size"), workload=("workload", "sum"),
                                      mean_km=("km", lambda x: float(np.average(x, weights=b.loc[x.index, "workload"] + 1))))
    s["utilisation"] = s.workload / capacity
    return s.reset_index()


def neighbours(bricks: pd.DataFrame, k: int = 6) -> dict[str, list[str]]:
    xy = np.column_stack([bricks.lon * KM_PER_DEG_LON, bricks.lat * KM_PER_DEG_LAT])
    d = np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1])
    np.fill_diagonal(d, np.inf)
    ids = bricks.brick_id.to_numpy()
    return {ids[i]: list(ids[np.argsort(d[i])[:k]]) for i in range(len(ids))}


def optimise(bricks: pd.DataFrame, terr: pd.DataFrame, wl: pd.Series, tolerance: float = 0.10, max_moves: int = 600) -> tuple[pd.Series, list[dict]]:
    """Return the new assignment (brick -> territory) and the list of moves.

    Each step considers every brick on a territory border and every adjacent territory in the same region, and
    makes the move that most reduces the region's squared deviation from its mean workload, discounted by the
    extra travel it causes. Chains of moves let load flow towards territories that are not direct neighbours of
    the heaviest one. Stops when every territory is within the tolerance or no move helps.
    """
    assign = bricks.set_index("brick_id").territory_id.copy()
    nb = neighbours(bricks, k=8)
    base = terr.set_index("territory_id")[["base_lon", "base_lat"]]
    pos = bricks.set_index("brick_id")[["lon", "lat", "region"]]
    terr_region = terr.set_index("territory_id").region
    targets = {r: wl.groupby(assign).sum().reindex(g).fillna(0).mean() for r, g in terr.groupby("region").territory_id}
    moves = []
    for _ in range(max_moves):
        load = wl.groupby(assign).sum().reindex(terr.territory_id).fillna(0)
        if all(abs(load[t] / targets[r] - 1) <= tolerance for t, r in zip(terr.territory_id, terr.region)):
            break
        best = None
        for brick, frm in assign.items():
            w = wl[brick]
            if w == 0:
                continue
            target = targets[pos.region[brick]]
            if load[frm] <= target:
                continue
            for to in {assign[o] for o in nb[brick]} - {frm}:
                if terr_region[to] != pos.region[brick]:
                    continue
                gain = (load[frm] - target) ** 2 + (load[to] - target) ** 2 - (load[frm] - w - target) ** 2 - (load[to] + w - target) ** 2
                if gain <= 0:
                    continue
                extra_km = dist_km(pos.lon[brick], pos.lat[brick], base.base_lon[to], base.base_lat[to]) - \
                    dist_km(pos.lon[brick], pos.lat[brick], base.base_lon[frm], base.base_lat[frm])
                score = gain / (1 + max(extra_km, 0) / 20)
                if best is None or score > best[0]:
                    best = (score, brick, frm, to)
        if best is None:
            break
        _, brick, frm, to = best
        assign[brick] = to
        moves.append({"brick_id": brick, "from": frm, "to": to, "workload": float(wl[brick])})
    return assign, moves


def headcount(summary_: pd.DataFrame, capacity: float) -> pd.DataFrame:
    """Representatives per region today and what the workload would justify (rounded, same total)."""
    g = summary_.groupby("region").agg(reps=("territory_id", "count"), workload=("workload", "sum"))
    ideal = g.workload / g.workload.sum() * g.reps.sum()
    g["justified_reps"] = np.floor(ideal).astype(int)
    rest = int(g.reps.sum() - g.justified_reps.sum())
    for r in (ideal - np.floor(ideal)).sort_values(ascending=False).index[:rest]:
        g.loc[r, "justified_reps"] += 1
    g["workload_per_rep"] = g.workload / g.reps
    g["utilisation"] = g.workload_per_rep / capacity
    return g.reset_index()


def compare(before: pd.DataFrame, after: pd.DataFrame) -> dict:
    def cv(x):
        return float(x.std() / x.mean())
    return {"workload_cv_before": cv(before.workload), "workload_cv_after": cv(after.workload),
            "max_min_ratio_before": float(before.workload.max() / before.workload.min()), "max_min_ratio_after": float(after.workload.max() / after.workload.min()),
            "over_capacity_before": int((before.utilisation > 1).sum()), "over_capacity_after": int((after.utilisation > 1).sum()),
            "mean_km_before": float(before.mean_km.mean()), "mean_km_after": float(after.mean_km.mean())}
