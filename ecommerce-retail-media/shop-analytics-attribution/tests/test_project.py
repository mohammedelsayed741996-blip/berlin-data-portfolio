"""Known answers: the simulator counts every planted fault, the warehouse has to find the same number."""

import duckdb
import pandas as pd
import pytest

from shop_analytics import analysis
from shop_analytics.simulate import simulate
from shop_analytics.warehouse import dbt, load


def one(con, sql):
    return con.execute(sql).fetchone()[0]


@pytest.mark.parametrize("fault, column", [
    ("duplicate_purchase_events", "duplicate_purchase_events"),
    ("payment_return_sessions", "payment_return_sessions"),
    ("misspelled_social_sessions", "sessions_with_bad_tag"),
    ("purchases_in_cents", "orders_with_wrong_value"),
    ("events_without_session_id", "events_without_session_id"),
    ("test_orders", "test_orders"),
    ("orders_without_any_event", "orders_without_event"),
])
def test_planted_fault_is_found(shop, con, fault, column):
    assert shop.planted[fault] > 0
    assert one(con, f"select sum({column}) from rpt_tracking_health_daily") == shop.planted[fault]


def test_overbilled_campaign_is_flagged(con):
    rows = con.execute("select campaign_id, cast(report_date as varchar) from rpt_retail_media_daily where billing_check_failed order by 2").fetchall()
    assert rows == [("RM-04", f"2026-11-{d}") for d in (17, 18, 19)]


def test_attribution_hands_out_exactly_the_shop_revenue(con):
    shop = one(con, "select sum(revenue_net_kept) from stg_shop__orders")
    for model, total in con.execute("select model, sum(revenue_net_kept) from fct_attribution group by 1").fetchall():
        assert total == pytest.approx(shop, abs=0.01), model


def test_weights_for_one_known_order(con):
    """Hand calculation of all models for the order with four visits that comes first."""
    order = one(con, "select min(order_id) from int_touchpoints where touches = 4")
    t = con.execute("select position, channel, days_before_order d from int_touchpoints where order_id = ? order by 1", [order]).df()
    decay = 0.5 ** (t.d / 7)
    owned = t.index[t.channel != "Direct"]
    lnd = owned.max() if len(owned) else 3
    expected = {"first_click": [1, 0, 0, 0], "last_click": [0, 0, 0, 1], "linear": [0.25] * 4,
                "position_based": [0.4, 0.1, 0.1, 0.4], "time_decay": list(decay / decay.sum()),
                "last_non_direct": [float(i == lnd) for i in range(4)]}
    got = con.execute("""select a.model, t.position, a.weight from fct_attribution a
        join int_touchpoints t using (order_id, session_key) where order_id = ?""", [order]).df()
    for model, weights in expected.items():
        w = got[got.model == model].set_index("position").weight.reindex(range(1, 5), fill_value=0)
        assert list(w) == pytest.approx(weights), model


def test_daily_runs_give_the_same_tables_as_a_full_build(shop, db, tmp_path):
    """Late events arrive after the first run of a day. The incremental model has to pick them up."""
    path = tmp_path / "daily.duckdb"
    for day in (50, 51, 52, 53):
        load(shop, path, upto_day=day)
        end = (pd.Timestamp("2026-10-01") + pd.Timedelta(days=day)).date()
        dbt("run" if day > 50 else "build", "--exclude", "resource_type:test", "--vars", f"{{end_date: '{end}'}}", db=path)
    con = duckdb.connect(str(path))
    con.execute(f"attach '{db}' as full_build (read_only)")
    # two days are still open, so compare the closed ones
    diff = """select count(*) from (
        (select * from stg_ga4__events where event_date <= date '2026-11-21'
         except all select * from full_build.stg_ga4__events where event_date <= date '2026-11-21')
        union all
        (select * from full_build.stg_ga4__events where event_date <= date '2026-11-21'
         except all select * from stg_ga4__events where event_date <= date '2026-11-21'))"""
    assert one(con, diff) == 0
    missing = one(con, "select count(*) from full_build.stg_ga4__events where event_date <= date '2026-11-21'")
    assert missing > 500_000
    con.close()


def test_markov_on_a_chain_solved_by_hand():
    paths = pd.DataFrame({"path": [["A", "B"], ["A"], ["B"]], "converted": [True, False, True], "revenue": [60.0, 0, 40.0]})
    # start>A 2/3, start>B 1/3, A>B 1/2, B>order 1: rate 2/3; without A 1/3; without B 0
    credit = analysis.markov_credit(paths)
    assert credit["A"] == pytest.approx(100 * 0.5 / 1.5)
    assert credit["B"] == pytest.approx(100 * 1.0 / 1.5)


def test_simulator_is_reproducible():
    a, b = simulate(users=2000, seed=7), simulate(users=2000, seed=7)
    pd.testing.assert_frame_equal(a.events, b.events)
    pd.testing.assert_frame_equal(a.order_items, b.order_items)


def test_no_email_or_name_in_the_warehouse(con):
    text = con.execute("""select string_agg(table_name || '.' || column_name, ' ') from duckdb_columns()
        where schema_name in ('main', 'analytics_ga4', 'shop_backend') and not internal""").fetchone()[0].lower()
    for word in ("email", "first_name", "last_name", "phone", "address", "ip_"):
        assert word not in text
    assert one(con, "select count(*) from stg_ga4__events where not has_consent and user_pseudo_id is not null") == 0
