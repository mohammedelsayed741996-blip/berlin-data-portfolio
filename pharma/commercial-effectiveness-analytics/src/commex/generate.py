"""Generate the synthetic exports: bricks, pseudonymous HCP master, CRM call log, brick-level market sales.

Built-in truths, written to raw/_truth.json and used only by tests:
  * calls lift Velorin's market share in a brick with diminishing returns (log of calls per target HCP);
  * representatives over-call HCPs they like, regardless of potential, so current calls are misallocated;
  * the current territory alignment has drifted, so workload differs a lot between representatives.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import CITIES, END, N_BRICKS, N_HCP, N_TERRITORIES, RAW, SEED, START

RESPONSE_BETA = 0.035      # share points gained per unit of log(1 + calls per target HCP per quarter)
SPECIALTIES = {"General practitioner": (0.70, 4.6, 0.55), "Diabetologist": (0.12, 6.3, 0.45), "Internist": (0.18, 5.4, 0.5)}  # share, log-mean potential, sd


def region_of(lon: float, lat: float) -> str:
    return ("Nord" if lat >= 51.2 else "Sued") + ("west" if lon < 10.5 else "ost")


def build(seed: int = SEED) -> dict:
    rng = np.random.default_rng(seed)
    # ---------------------------------------------------------------- bricks
    names = list(CITIES)
    w = np.array([CITIES[c][2] for c in names])
    rows = []
    for i in range(N_BRICKS):
        if rng.random() < 0.72:
            c = names[rng.choice(len(names), p=w / w.sum())]
            lon, lat = CITIES[c][0] + rng.normal(0, 0.35), CITIES[c][1] + rng.normal(0, 0.22)
        else:
            lon, lat = rng.uniform(6.3, 14.8), rng.uniform(47.6, 54.6)
        rows.append({"brick_id": f"BR{i + 1:04d}", "lon": round(lon, 3), "lat": round(lat, 3), "region": region_of(lon, lat),
                     "population_k": round(float(rng.lognormal(3.4, 0.5)), 1)})
    bricks = pd.DataFrame(rows)

    # ---------------------------------------------------------------- current territories: an old alignment that drifted
    centres = []
    for r, g in bricks.groupby("region"):
        k = N_TERRITORIES // 4
        pick = g.sample(k, random_state=seed + len(centres)).index
        for j, idx in enumerate(pick):
            centres.append({"territory_id": f"{r[:1]}{r[4:5].upper()}{j + 1:02d}", "region": r, "lon": bricks.lon[idx], "lat": bricks.lat[idx]})
    centres = pd.DataFrame(centres)
    bricks["territory_id"] = ""
    for r, g in bricks.groupby("region"):
        c = centres[centres.region == r]
        d = ((g.lon.to_numpy()[:, None] - c.lon.to_numpy()[None]) * 0.62) ** 2 + (g.lat.to_numpy()[:, None] - c.lat.to_numpy()[None]) ** 2
        bricks.loc[g.index, "territory_id"] = c.territory_id.to_numpy()[d.argmin(axis=1)]

    # ---------------------------------------------------------------- HCPs (pseudonymous)
    spec = rng.choice(list(SPECIALTIES), N_HCP, p=[v[0] for v in SPECIALTIES.values()])
    brick_idx = rng.choice(N_BRICKS, N_HCP, p=bricks.population_k / bricks.population_k.sum())
    potential = np.array([rng.lognormal(SPECIALTIES[s][1], SPECIALTIES[s][2]) for s in spec])
    adoption_latent = np.clip(rng.beta(2.2, 2.6, N_HCP) + np.where(spec == "Diabetologist", 0.12, 0), 0, 1)
    ladder = np.clip(np.round(1 + 4 * adoption_latent + rng.normal(0, 0.45, N_HCP)), 1, 5).astype(int)
    liking = rng.gamma(1.2, 1.0, N_HCP)                      # how much the rep likes visiting this doctor
    hcp = pd.DataFrame({"hcp_id": [f"H{100000 + i}" for i in range(N_HCP)], "brick_id": bricks.brick_id.to_numpy()[brick_idx],
                        "specialty": spec, "patients_per_quarter": np.round(potential).astype(int), "adoption_ladder": ladder,
                        "practice_type": rng.choice(["Single practice", "Group practice", "MVZ"], N_HCP, p=[.55, .33, .12]),
                        "accepts_f2f": rng.random(N_HCP) > 0.18})

    # ---------------------------------------------------------------- CRM calls: driven by liking more than potential
    months = pd.date_range(START, END, freq="MS")
    rate = 0.55 * liking / liking.mean() + 0.45 * (potential / potential.mean()) ** 0.3
    rate = rate / rate.mean() * 0.62                          # about 7.4 calls per HCP-year on average
    calls = []
    for m in months:
        n = rng.poisson(rate * (0.8 if m.month in (8, 12) else 1.0))
        for i in np.nonzero(n)[0]:
            for _ in range(n[i]):
                calls.append({"month": m, "hcp_id": hcp.hcp_id[i], "channel": "face_to_face" if hcp.accepts_f2f[i] and rng.random() < 0.72 else "remote",
                              "duration_min": int(rng.integers(8, 25))})
    calls = pd.DataFrame(calls)
    calls.insert(0, "call_id", [f"C{1_000_000 + k}" for k in range(len(calls))])
    calls["day"] = [m + pd.Timedelta(days=int(d)) for m, d in zip(calls.month, rng.integers(0, 27, len(calls)))]
    calls = calls.drop(columns="month")
    calls["day"] = calls.day.dt.strftime("%Y-%m-%d")

    # ---------------------------------------------------------------- brick-level market sales (units) and Velorin share
    hcp_b = hcp.merge(bricks[["brick_id"]], on="brick_id")
    pot_b = hcp_b.groupby("brick_id").patients_per_quarter.sum().reindex(bricks.brick_id).fillna(0)
    adop_b = hcp_b.assign(a=adoption_latent).groupby("brick_id").a.mean().reindex(bricks.brick_id).fillna(0.4)
    cm = calls.assign(month=pd.to_datetime(calls.day).dt.to_period("M").dt.to_timestamp()).merge(hcp[["hcp_id", "brick_id"]], on="hcp_id")
    calls_bm = cm.groupby(["brick_id", "month"]).size().unstack(fill_value=0).reindex(index=bricks.brick_id, columns=months, fill_value=0)
    n_hcp_b = hcp.groupby("brick_id").size().reindex(bricks.brick_id).fillna(1).clip(lower=1)
    region_base = bricks.set_index("brick_id").region.map({"Nordwest": 0.10, "Nordost": 0.13, "Suedwest": 0.09, "Suedost": 0.11})
    sales = []
    for k, m in enumerate(months):
        lo = max(0, k - 2)
        intensity = calls_bm.iloc[:, lo: k + 1].sum(axis=1) / n_hcp_b           # calls per HCP in the last three months
        trend = 1 + 0.012 * k
        market = (pot_b * 0.9 * trend * rng.lognormal(0, 0.06, N_BRICKS)).round()
        share = np.clip(region_base + 0.10 * (adop_b - 0.45) + RESPONSE_BETA * np.log1p(intensity) + 0.004 * k + rng.normal(0, 0.012, N_BRICKS), 0.01, 0.6)
        comp_split = rng.dirichlet([6, 4], N_BRICKS)
        sales.append(pd.DataFrame({"brick_id": bricks.brick_id, "month": m.strftime("%Y-%m"), "market_units": market.to_numpy(),
                                   "velorin_units": (market * share).round().to_numpy(),
                                   "competitor_a_units": (market * (1 - share) * comp_split[:, 0]).round().to_numpy(),
                                   "competitor_b_units": (market * (1 - share) * comp_split[:, 1]).round().to_numpy()}))
    sales = pd.concat(sales, ignore_index=True)
    sales["market_units"] = sales[["velorin_units", "competitor_a_units", "competitor_b_units"]].sum(axis=1)

    truth = {"response_beta": RESPONSE_BETA, "corr_calls_liking": round(float(np.corrcoef(rate, liking)[0, 1]), 6),
             "corr_calls_potential": round(float(np.corrcoef(rate, potential)[0, 1]), 6)}
    return {"bricks": bricks, "territories": centres, "hcp": hcp, "calls": calls, "sales": sales, "truth": truth}


def write(raw=RAW, seed: int = SEED) -> dict:
    raw.mkdir(parents=True, exist_ok=True)
    d = build(seed)
    d["bricks"].to_csv(raw / "bricks.csv", index=False)
    d["territories"].rename(columns={"lon": "base_lon", "lat": "base_lat"}).to_csv(raw / "territories.csv", index=False)
    d["hcp"].to_csv(raw / "hcp_master.csv", index=False)
    d["calls"].to_csv(raw / "crm_calls.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    d["sales"].to_csv(raw / "brick_sales.csv", index=False)
    (raw / "_truth.json").write_text(json.dumps(d["truth"], indent=1))
    return d


def load(raw=RAW) -> dict:
    return {"bricks": pd.read_csv(raw / "bricks.csv"), "territories": pd.read_csv(raw / "territories.csv"), "hcp": pd.read_csv(raw / "hcp_master.csv"),
            "calls": pd.read_csv(raw / "crm_calls.csv.gz", parse_dates=["day"]), "sales": pd.read_csv(raw / "brick_sales.csv")}
