"""Paths, seed and the setting of the fictional company.

Lindenhof Pharma (invented) sells Velorin, an invented once-weekly diabetes injectable, in Germany against two
invented competitors. Its field force has 24 representatives in four regions. Doctors appear only as
pseudonymous IDs with specialty, region and practice attributes; there are no names, addresses or other
identifying data, and prescription sales exist only at brick (regional) level, as with German market data.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW, MODEL = ROOT / "data" / "raw", ROOT / "data" / "model"
OUTPUTS = ROOT / "outputs"
FIGURES = OUTPUTS / "figures"
SEED = 20261201

START, END = "2024-11-01", "2026-10-01"   # 24 months of market data and CRM activity
N_BRICKS, N_HCP, N_TERRITORIES = 420, 6200, 24

# Call plan per segment (calls per year) and minutes per call including travel share
CALL_PLAN = {"A": 12, "B": 8, "C": 4, "D": 0}
MINUTES_PER_CALL = {"face_to_face": 45, "remote": 25}
REP_CAPACITY_CALLS = 1800                  # calls a representative can make in a year (about 9 a day, face to face and remote)

CITIES = {  # (lon, lat, weight) for placing bricks where people live
    "Berlin": (13.40, 52.52, 3.6), "Hamburg": (9.99, 53.55, 1.9), "Muenchen": (11.58, 48.14, 1.5), "Koeln": (6.96, 50.94, 1.1),
    "Frankfurt": (8.68, 50.11, 0.8), "Stuttgart": (9.18, 48.78, 0.6), "Duesseldorf": (6.77, 51.23, 0.6), "Leipzig": (12.37, 51.34, 0.6),
    "Dortmund": (7.47, 51.51, 0.6), "Dresden": (13.74, 51.05, 0.55), "Hannover": (9.73, 52.37, 0.55), "Nuernberg": (11.08, 49.45, 0.5),
    "Bremen": (8.80, 53.08, 0.5), "Rostock": (12.10, 54.09, 0.2), "Freiburg": (7.85, 47.99, 0.25), "Kassel": (9.48, 51.31, 0.2),
    "Erfurt": (11.03, 50.98, 0.2), "Regensburg": (12.10, 49.01, 0.15), "Kiel": (10.12, 54.32, 0.2), "Saarbruecken": (6.99, 49.23, 0.2),
}
