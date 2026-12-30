"""Settings shared by the simulator, the warehouse loader and the reports."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
DBT_DIR = PROJECT / "dbt_project"

START = dt.date(2026, 10, 1)
DAYS = 61                              # 1 October to 30 November 2026
END = START + dt.timedelta(days=DAYS - 1)
REPORT_START = dt.date(2026, 11, 1)    # October only fills the 30-day lookback
SEED = 42
USERS = 40_000
VAT = 0.19

CHANNELS = ["Direct", "Organic Search", "Email", "Paid Search Brand", "Paid Search Generic",
            "Paid Shopping", "Paid Social", "Display", "Affiliate"]
PAID = CHANNELS[3:]

# Per channel: visits per user, link to purchase intent, conversion base, lasting ad effect,
# chance of causing a later visit, and the share of visits that would have come anyway.
#            rate  intent  base  effect  follow  substitute
PARAMS = {
    "Direct":              (0.35, 0.8, 0.30, 0.00, 0.00, 1.00),
    "Organic Search":      (0.50, 0.5, 0.00, 0.00, 0.10, 1.00),
    "Email":               (0.30, 0.5, 0.30, 0.15, 0.00, 0.50),
    "Paid Search Brand":   (0.18, 0.9, 1.00, 0.00, 0.00, 0.85),
    "Paid Search Generic": (0.22, 0.3, 0.10, 0.25, 0.15, 0.35),
    "Paid Shopping":       (0.35, 0.3, 0.40, 0.30, 0.15, 0.30),
    "Paid Social":         (0.90, 0.0, -0.90, 0.55, 0.22, 0.05),
    "Display":             (0.50, 0.0, -1.40, 0.15, 0.08, 0.05),
    "Affiliate":           (0.12, 0.6, 1.10, 0.00, 0.00, 0.75),
}
FOLLOW_UP = {"Direct": 0.4, "Paid Search Brand": 0.3, "Organic Search": 0.2, "Affiliate": 0.1}
COST_PER_VISIT = {"Paid Search Brand": 0.35, "Paid Search Generic": 0.95, "Paid Shopping": 0.55,
                  "Paid Social": 0.45, "Display": 0.25, "Affiliate": 0.80}

# channel: (utm_source, utm_medium, utm_campaign)
UTM = {
    "Direct": (None, None, None),
    "Organic Search": ("google", "organic", None),
    "Email": ("newsletter", "email", "weekly_news"),
    "Paid Search Brand": ("google", "cpc", "search_brand_de"),
    "Paid Search Generic": ("google", "cpc", "search_generic_de"),
    "Paid Shopping": ("google", "cpc", "shopping_de"),
    "Paid Social": ("facebook", "paid_social", "prospecting_de"),
    "Display": ("dv360", "display", "awareness_de"),
    "Affiliate": ("awin", "affiliate", "voucher_partners"),
}

RM_CAMPAIGNS = [("RM-01", "Nordhaus", 0.42), ("RM-02", "Lindgruen", 0.35), ("RM-03", "Kopfsteinpflaster", 0.55),
                ("RM-04", "Havelwerk", 0.48), ("RM-05", "Morgenrot", 0.30), ("RM-06", "Feldweg", 0.60)]
