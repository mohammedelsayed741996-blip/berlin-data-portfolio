"""Run everything: simulate, load, dbt build, analysis, charts.

    PYTHONPATH=src python -m shop_analytics.pipeline            # all outputs, about 2 minutes
    PYTHONPATH=src python -m shop_analytics.pipeline --quick    # one run instead of five
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from . import analysis, reporting
from . import config as C
from .simulate import simulate
from .warehouse import dbt, load


def build(db: Path, seed: int = C.SEED):
    """Simulate one shop, load it and build all dbt models and tests."""
    db.parent.mkdir(parents=True, exist_ok=True)
    db.unlink(missing_ok=True)
    shop = simulate(seed=seed)
    load(shop, db)
    dbt("build", db=db)
    return shop


def errors_over_seeds(workdir: Path, seeds=(C.SEED, 1, 2, 3, 4)) -> pd.DataFrame:
    out = {}
    for seed in seeds:
        db = workdir / f"seed_{seed}.duckdb"
        shop = build(db, seed)
        con = analysis.connect(db)
        out[seed] = analysis.compare_with_truth(con, shop.truth)[1].iloc[:, 0]
        con.close()
        db.unlink()
    return pd.DataFrame(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--output", default="outputs")
    args = ap.parse_args()
    out, work = Path(args.output), Path("workdir")

    shop = build(work / "shop.duckdb")
    con = analysis.connect(work / "shop.duckdb")
    table, _ = analysis.compare_with_truth(con, shop.truth)
    pages = analysis.payment_page_effect(con)
    scan = analysis.scan_estimate(con)
    errors = errors_over_seeds(work, (C.SEED,) if args.quick else (C.SEED, 1, 2, 3, 4))
    partner = con.execute("""select campaign_id, brand, sum(impressions) as impressions, sum(billed_clicks) as billed_clicks,
        sum(clicks_on_site) as clicks_on_site, round(sum(billed_eur), 2) as billed_eur, sum(orders) as orders,
        round(sum(sales_net), 2) as sales_net, round(sum(sales_net) / sum(billed_eur), 2) as roas,
        sum(cast(billing_check_failed as int)) as days_failed_billing_check
        from rpt_retail_media_daily group by 1, 2 order by 1""").df()

    out.mkdir(exist_ok=True)
    table.round(2).to_csv(out / "attribution_november.csv")
    errors.round(4).to_csv(out / "model_error_by_seed.csv")
    partner.to_csv(out / "retail_media_report.csv", index=False)
    scan.round(4).to_csv(out / "scan_estimate.csv", index=False)
    pages.to_csv(out / "payment_pages_before_repair.csv", index=False)
    summary = {
        "events": len(shop.events), "orders": len(shop.orders),
        "visits": con.execute("select count(*) from int_sessions").fetchone()[0],
        "planted": shop.planted,
        "roas_last_click": (table.last_click / table.spend)[C.PAID].round(2).to_dict(),
        "roas_true": (table.truth / table.spend)[C.PAID].round(2).to_dict(),
        "misplaced_credit_mean": errors.mean(axis=1).round(3).to_dict(),
        "payment_page_order_share": round(float(pages.orders[0] / pages.orders.sum()), 4),
        "revenue_not_trackable_share": round(float(table.last_click["Not trackable"] / table.last_click.sum()), 3),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    reporting.plot_roas(table, out / "figures/roas_last_click_vs_true.png")
    reporting.plot_model_error(errors, out / "figures/model_error.png")
    reporting.plot_payment_pages(pages, out / "figures/payment_pages.png")
    con.close()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
