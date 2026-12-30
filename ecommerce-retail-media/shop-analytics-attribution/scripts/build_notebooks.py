"""Build and execute the project notebooks without Jupyter.

Each code cell runs in one shared namespace and its output is saved, so the files open
with results on GitHub and in Google Colab.

Run from the project folder:  python scripts/build_notebooks.py
"""

from __future__ import annotations

import ast
import base64
import contextlib
import io
import json
import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
PROJECT = Path(__file__).resolve().parents[1]
NB_DIR = PROJECT / "notebooks"
BASE = "https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/ecommerce-retail-media/shop-analytics-attribution/notebooks"

SETUP = '''import os, sys, subprocess, warnings
from pathlib import Path

REPO = "https://github.com/mohammedelsayed741996-blip/berlin-data-portfolio.git"
PROJECT = "ecommerce-retail-media/shop-analytics-attribution"

if "google.colab" in sys.modules:
    if not Path("/content/berlin-data-portfolio").exists():
        subprocess.run(["git", "clone", "--depth", "1", REPO, "/content/berlin-data-portfolio"], check=True)
    os.chdir(f"/content/berlin-data-portfolio/{PROJECT}")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"], check=True)
else:
    here = Path.cwd()
    while not (here / "src" / "shop_analytics").exists() and here != here.parent:
        here = here.parent
    os.chdir(here)

sys.path.insert(0, str(Path.cwd() / "src"))
warnings.filterwarnings("ignore")
import pandas as pd
pd.set_option("display.max_columns", 30)
pd.set_option("display.width", 160)
from IPython.display import Image, display
print("Project folder:", Path.cwd().name)'''

BUILD = '''from shop_analytics import analysis, reporting
from shop_analytics.pipeline import build

db = Path("workdir/notebook.duckdb")
if "con" in globals():
    con.close()
shop = build(db)                       # simulate, load, dbt build with all tests (about 20 seconds)
con = analysis.connect(db)
q = lambda sql: con.execute(sql).df()
print(f"{len(shop.events):,} events, {len(shop.orders):,} orders, dbt build and tests passed")'''


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text}


def code(text: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": text}


def title(text: str, name: str, intro: str) -> dict:
    return md(f"# {text}\n\n[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)]({BASE}/{name})\n\n{intro}")


NB1 = [
    title("GA4 data and tracking checks", "01_ga4_data_and_tracking_checks.ipynb",
          "A simulated fashion shop, 1 October to 30 November 2026. The events have the nested shape of the GA4 BigQuery export. "
          "The simulator plants eight tracking and billing faults and counts them. This notebook checks that the warehouse finds the same numbers. All data is synthetic."),
    code(SETUP), code(BUILD),
    md("## What a raw GA4 row looks like\n\nParameters sit in a repeated field, so even the session ID has to be unpacked first."),
    code('''row = con.execute("select * from analytics_ga4.events where event_name = 'purchase' and user_pseudo_id is not null limit 1").df().iloc[0]
for k, v in row.items():
    print(f"{k:<26}{v}")'''),
    md("## Planted faults against findings"),
    code('''found = q("""select sum(duplicate_purchase_events) duplicate_purchase_events, sum(payment_return_sessions) payment_return_sessions,
    sum(sessions_with_bad_tag) misspelled_social_sessions, sum(orders_with_wrong_value) purchases_in_cents,
    sum(events_without_session_id) events_without_session_id, sum(test_orders) test_orders,
    sum(orders_without_event) orders_without_any_event from rpt_tracking_health_daily""").iloc[0]
pd.DataFrame({"planted": pd.Series(shop.planted), "found": found}).dropna().astype(int)'''),
    md("## Payment pages take the credit\n\nPayPal and Klarna send shoppers back to the shop. GA4 opens a new session with the payment page as its source, right before the purchase. "
       "Last click then credits the payment page. The model `int_events_sessionised` joins that session to the visit before it."),
    code('''pages = analysis.payment_page_effect(con)
display(Image(filename=str(reporting.plot_payment_pages(pages, Path("outputs/figures/payment_pages.png")))))
pages'''),
    md("## Which orders cannot be attributed?\n\nShoppers who refuse analytics cookies have no user ID in the export, and ad blockers remove the events altogether. "
       "Their orders stay in the reports as `Not trackable`."),
    code('''q("""select sum(orders) orders, sum(orders_without_event) no_event, sum(orders_without_consent) no_consent,
    round(100.0 * (sum(orders_without_event) + sum(orders_without_consent)) / sum(orders), 1) as not_trackable_pct
    from rpt_tracking_health_daily""")'''),
]

NB2 = [
    title("Attribution models against a known truth", "02_attribution_vs_truth.ipynb",
          "Real shops never see what an ad really caused. This simulated one does, so seven attribution models can be marked like an exam."),
    code(SETUP), code(BUILD),
    md("## One order, six ways to share it"),
    code('''order = con.execute("select min(order_id) from int_touchpoints where touches = 4").fetchone()[0]
q(f"""select t.position, t.channel, round(t.days_before_order, 1) as days_before,
    round(max(case when model = 'first_click' then weight end), 2) as first_click,
    round(max(case when model = 'last_click' then weight end), 2) as last_click,
    round(max(case when model = 'last_non_direct' then weight end), 2) as last_non_direct,
    round(max(case when model = 'linear' then weight end), 2) as linear,
    round(max(case when model = 'time_decay' then weight end), 2) as time_decay,
    round(max(case when model = 'position_based' then weight end), 2) as position_based
    from int_touchpoints t left join fct_attribution a using (order_id, session_key)
    where order_id = '{order}' group by 1, 2, 3 order by 1""").fillna(0)'''),
    md("## Every model hands out exactly the revenue of the shop database"),
    code('''q("""select model, round(sum(revenue_net_kept), 2) as attributed,
    (select round(sum(revenue_net_kept), 2) from stg_shop__orders) as shop_database
    from fct_attribution group by 1 order by 1""")'''),
    md("## Credit per channel in November\n\n`truth` is the net revenue the simulator loses when a channel is switched off."),
    code('''table, error = analysis.compare_with_truth(con, shop.truth)
table.round(0)'''),
    code('''display(Image(filename=str(reporting.plot_roas(table, Path("outputs/figures/roas_last_click_vs_true.png")))))'''),
    md("Last click reports 7.47 euros of revenue per euro of brand search spend. The ads caused 1.33, because most of those shoppers were on their way to the shop anyway. "
       "Paid social looks like a loss at 0.47 and really returns 1.74."),
    md("## How far off is each model?\n\nThe score is the share of paid-channel credit that would have to move to match the truth. The five dots are five separately simulated shops, saved by the pipeline."),
    code('''errors = pd.read_csv("outputs/model_error_by_seed.csv", index_col=0)
display(Image(filename=str(reporting.plot_model_error(errors, Path("outputs/figures/model_error.png")))))
errors.assign(mean=errors.mean(axis=1)).sort_values("mean").round(3)'''),
    md("First click scores best here because paid social starts many journeys in this shop. That is a property of the simulator settings in `config.py`, so it is no general rule. "
       "Even the best rule misplaces 18% of the credit. In a real shop, a geo or holdout test is the way to find out what a channel causes."),
]

NB3 = [
    title("BigQuery cost and partner reporting", "03_bigquery_cost_and_retail_media.ipynb",
          "Two things a shop analytics team ships every day: tables that are cheap to query, and a report that advertising partners can check."),
    code(SETUP), code(BUILD),
    md("## How much data does one dashboard question read?\n\nThe question is November visits and revenue by channel. BigQuery bills on-demand queries for the columns they reference in the partitions they touch. "
       "The figures are estimates from BigQuery's documented size per data type, calculated on this data. They were not measured on a BigQuery account."),
    code('''analysis.scan_estimate(con).assign(mb=lambda d: d.mb.round(3), vs_first=lambda d: (100 * d.vs_first).round(2).astype(str) + "%").drop(columns="bytes")'''),
    md("The staging table still holds every event, so partitioning only halves the scan. The big step is the daily report table."),
    md("## The model behind the event table\n\nIn BigQuery it is partitioned by day, clustered by event name and user, and each run rewrites the last two days plus the new one, because GA4 delivers some events late."),
    code('''print(Path("dbt_project/models/staging/stg_ga4__events.sql").read_text()[:1900])'''),
    md("## Sponsored products: the partner report\n\nA sale counts for a campaign when the shopper clicked an ad of the same brand in the 14 days before the order."),
    code('''q("""select campaign_id, brand, sum(impressions)::int impressions, sum(billed_clicks)::int billed_clicks, sum(clicks_on_site)::int clicks_on_site,
    round(sum(billed_eur), 2) billed_eur, sum(orders)::int orders, round(sum(sales_net), 2) sales_net, round(sum(sales_net) / sum(billed_eur), 2) roas
    from rpt_retail_media_daily group by 1, 2 order by 1""")'''),
    md("## Is the bill right?\n\nThe ad server counts all shoppers and GA4 misses about 5% of them because of ad blockers, so a small gap is normal. RM-04 is billed far more clicks than the shop saw on three days."),
    code('''q("""select cast(report_date as varchar) as day, campaign_id, brand, billed_clicks, clicks_on_site::int clicks_on_site,
    round((billed_clicks - clicks_on_site) * 0.48, 2) as disputed_eur
    from rpt_retail_media_daily where billing_check_failed order by 1""")'''),
]


class _CapturedImage:
    def __init__(self, filename: str) -> None:
        self.data = Path(filename).read_bytes()


def _execute(cells: list[dict], workdir: Path) -> None:
    """Run code cells in a shared namespace and store their outputs."""
    shown: list = []
    # Stand-ins for IPython.display; the import line is skipped when executing here.
    ns: dict = {"__name__": "__main__", "Image": lambda filename: _CapturedImage(filename),
                "display": lambda obj: shown.append(obj)}
    old_cwd = os.getcwd()
    os.chdir(workdir)
    count = 0
    try:
        for cell in cells:
            if cell["cell_type"] != "code":
                continue
            count += 1
            shown.clear()
            src = cell["source"].replace("from IPython.display import Image, display", "pass")
            tree = ast.parse(src)
            last_expr = None
            if tree.body and isinstance(tree.body[-1], ast.Expr):
                last_expr = ast.Expression(tree.body.pop().value)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(compile(tree, f"<cell {count}>", "exec"), ns)
                result = eval(compile(last_expr, f"<cell {count}>", "eval"), ns) if last_expr else None
            outputs = []
            printed = buf.getvalue()
            for obj in list(shown):
                outputs.append(_display_output(obj))
            if printed:
                # Keep print output ahead of images, like a real kernel would for this code.
                outputs.insert(0, {"name": "stdout", "output_type": "stream", "text": printed})
            if result is not None:
                out = _display_output(result)
                out["output_type"] = "execute_result"
                out["execution_count"] = count
                outputs.append(out)
            cell["outputs"] = outputs
            cell["execution_count"] = count
    finally:
        if "con" in ns:
            ns["con"].close()
        os.chdir(old_cwd)


def _display_output(obj) -> dict:
    if isinstance(obj, _CapturedImage):
        return {"output_type": "display_data", "metadata": {},
                "data": {"image/png": base64.b64encode(obj.data).decode(), "text/plain": "<IPython.core.display.Image object>"}}
    data = {"text/plain": repr(obj)}
    if hasattr(obj, "_repr_html_"):
        html = obj._repr_html_()
        if html:
            data["text/html"] = html
    return {"output_type": "display_data", "metadata": {}, "data": data}


def _write(cells: list[dict], path: Path) -> None:
    for c in cells:
        lines = c["source"].splitlines(keepends=True)
        c["source"] = lines
        for o in c.get("outputs", []):
            if "text" in o:
                o["text"] = o["text"].splitlines(keepends=True)
            for k in ("text/plain", "text/html"):
                if k in o.get("data", {}):
                    o["data"][k] = o["data"][k].splitlines(keepends=True)
    nb = {
        "cells": cells,
        "metadata": {
            "colab": {"provenance": []},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.11"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    for i, c in enumerate(cells):
        c["id"] = f"cell-{i:02d}"
    path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    NB_DIR.mkdir(exist_ok=True)
    books = {"01_ga4_data_and_tracking_checks.ipynb": NB1, "02_attribution_vs_truth.ipynb": NB2,
             "03_bigquery_cost_and_retail_media.ipynb": NB3}
    for name, cells in books.items():
        cells = [dict(c) for c in cells]
        _execute(cells, NB_DIR)
        _write(cells, NB_DIR / name)
        print(f"built and executed {name}: {sum(c['cell_type'] == 'code' for c in cells)} code cells")


if __name__ == "__main__":
    main()
