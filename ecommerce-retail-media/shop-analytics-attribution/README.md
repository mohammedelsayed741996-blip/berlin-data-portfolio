# Shop analytics: GA4 events, attribution and retail media reporting

Which ads bring in the revenue of an online fashion shop? This project answers that from raw GA4 events: a dbt project written for BigQuery cleans the tracking data, shares each order's revenue between marketing channels, and builds a report for advertising partners.

The shop is simulated, so the true effect of every channel is known. That makes it possible to mark the attribution models against a right answer, which real data does not have.

| Notebook | What it shows | Run it |
|---|---|---|
| 01 GA4 data and tracking checks | nested GA4 rows, planted faults against findings, payment pages | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/ecommerce-retail-media/shop-analytics-attribution/notebooks/01_ga4_data_and_tracking_checks.ipynb) |
| 02 Attribution against the truth | seven models, return on ad spend, error over five runs | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/ecommerce-retail-media/shop-analytics-attribution/notebooks/02_attribution_vs_truth.ipynb) |
| 03 BigQuery cost and partner reporting | scan size estimates, sponsored products report, billing check | [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/ecommerce-retail-media/shop-analytics-attribution/notebooks/03_bigquery_cost_and_retail_media.ipynb) |

## Results

The data covers 1 October to 30 November 2026: 829,312 events, 118,426 visits and 3,448 orders. October fills the 30-day lookback, and the results below are for November.

![Return on ad spend: last click against the truth](outputs/figures/roas_last_click_vs_true.png)

- Last click reports €7.47 of revenue per euro spent on brand search. The ads caused €1.33, because most of these shoppers were already on their way to the shop.
- Paid social looks like a loss at €0.47 and really returns €1.74. A budget cut based on last click would hit the wrong channel.
- Over five simulated shops, last click puts 45% of the paid credit on the wrong channel. First click misplaces 18%, Markov and linear 24%.

![Share of credit on the wrong channel by model](outputs/figures/model_error.png)

### Payment pages

PayPal and Klarna send shoppers back to the shop after payment, and GA4 opens a new session with the payment page as its source. Without a repair, 31% of the trackable orders in November belong to a payment page, more than to any marketing channel.

![Last-click revenue before the repair](outputs/figures/payment_pages.png)

### Planted faults

The simulator plants eight tracking and billing faults and counts them. The tests compare its count with what the warehouse reports.

| Fault | Planted | Found | What the models do |
|---|---|---|---|
| Payment pages open new sessions | 839 | 839 | join the session to the visit before it |
| Thank-you page reload repeats the purchase | 86 | 86 | keep the first event per order |
| Black Week campaign tagged `FB / Paid-Social ` by hand | 8,081 visits | 8,081 | clean the tag, map it to a channel in a seed file |
| Release sends the order value in cents | 94 orders | 94 | take revenue from the shop database |
| Session ID missing on two days | 6,558 events | 6,558 | rebuild visits with the 30-minute rule |
| Test orders from the office | 12 | 12 | exclude internal traffic |
| Events arrive up to two days late | 24,932 | see below | rewrite the last two days on every run |
| Ad server bills repeated clicks | 3 days | 3 days | flag the campaign in the partner report |

For late events, a test runs four daily loads and compares the closed days with a full build. All rows are the same.

About 21% of the orders cannot be tied to a visit, because the shopper refused analytics cookies or blocks the script. Their revenue stays in every report as `Not trackable`.

### Query size in BigQuery

One dashboard question: November visits and revenue by channel. The estimates apply BigQuery's documented size per data type to the referenced columns and partitions of this dataset.

| Source | Data read |
|---|---|
| Raw GA4 export, no date filter | 92.0 MB |
| Raw GA4 export, November only | 59.4 MB |
| `stg_ga4__events`, partition filter | 41.7 MB |
| `rpt_channel_daily` | 0.01 MB |

## Architecture

```mermaid
flowchart LR
    GA4[GA4 export<br/>nested events, one table per day] --> STG[stg_ga4__events<br/>incremental, partitioned, clustered]
    DB[(Shop database<br/>orders, items, products)] --> ORD[stg_shop__orders]
    ADS[Ad costs] --> CH
    SRV[Ad server] --> RM
    STG --> EV[int_events_sessionised<br/>session repairs] --> SES[int_sessions<br/>channel mapping]
    EV --> OV[int_order_visits]
    SES --> TP[int_touchpoints<br/>30-day lookback]
    OV --> TP
    ORD --> TP --> ATT[fct_attribution<br/>six rule-based models]
    ATT --> CH[rpt_channel_daily]
    SES --> CH
    EV --> RM[rpt_retail_media_daily]
    STG --> TH[rpt_tracking_health_daily]
    TP --> MK[Markov model<br/>Python]
```

- The SQL is written for BigQuery and also runs on DuckDB. The few functions that differ sit in `dbt_project/macros/cross_db.sql`.
- `stg_ga4__events` is partitioned by day and clustered by event name and user. Each run replaces whole days, with `insert_overwrite` in BigQuery and `delete+insert` in DuckDB.
- `fct_attribution` has one row per order, visit and model. A test checks that every model hands out exactly the revenue in the shop database, €160,088.53 net after returns.
- 26 dbt tests and 14 Python tests run in CI. One Python test checks the weights of an order by hand calculation, another solves a small Markov chain on paper.

### BigQuery SQL without a cloud account

`scripts/run_on_emulator.py` builds all models and tests on the open-source [BigQuery emulator](https://github.com/goccy/bigquery-emulator) with a small shop of 3,510 events and compares nine results with DuckDB. They are identical, and CI repeats the check on every push. The comparison found one difference during development: `last_value(... ignore nulls)` returned other sessions on the emulator than on DuckDB. The model now uses a form that gives the same result on both.

## Run it

```bash
cd ecommerce-retail-media/shop-analytics-attribution
pip install -r requirements.txt
python -m pytest -q                                   # about 1 minute
PYTHONPATH=src python -m shop_analytics.pipeline      # all outputs, about 1 minute
```

With your own Google Cloud project, install `requirements-bigquery.txt`, set `GCP_PROJECT`, load the source tables and run `dbt build --target bigquery --profiles-dir .` in `dbt_project`. The profile stops any query above 1 GB.

## Limits

- The project has not run on a BigQuery account yet. The emulator checks the SQL, but it has no partition pruning and no multi-statement scripts, so the `insert_overwrite` run is generated by dbt and untested. The query sizes are estimates.
- The truth depends on the simulator settings in `src/shop_analytics/config.py`. First click scores best because paid social starts many journeys in this shop. Another shop would rank the models differently.
- Even the best rule misplaces 18% of the credit. In practice a geo or holdout test is needed to learn what a channel causes.
- One shopper has one device here. Switching between phone and laptop would make attribution harder.

## Privacy (GDPR and BDSG)

All data is synthetic. Shoppers are random IDs, shoppers without consent have no ID at all, and a test checks that no table has a column for names, e-mail addresses, phone numbers or IP addresses.

Built with SQL, dbt, BigQuery SQL, DuckDB, Python, pandas, pytest, Docker and GitHub Actions.
