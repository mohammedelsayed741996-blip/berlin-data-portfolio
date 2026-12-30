"""Simulate a fashion shop: visits, orders, GA4-style events and backend tables.

The simulator knows what each channel really caused. That truth is saved next to the
raw data, so the attribution models can be compared with it later. Tracking faults are
planted on purpose and counted in `planted`.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import numpy as np
import pandas as pd

from . import config as C

DAY_US = 86_400_000_000
EPOCH_DAY = (pd.Timestamp(C.START) - pd.Timestamp("1970-01-01")).days


@dataclass
class Shop:
    events: pd.DataFrame        # flat events, one row each, with the day they arrive
    event_items: pd.DataFrame   # event_id to product
    orders: pd.DataFrame
    order_items: pd.DataFrame
    products: pd.DataFrame
    ad_spend: pd.DataFrame
    rm_campaigns: pd.DataFrame
    rm_ad_server: pd.DataFrame
    truth: pd.DataFrame
    planted: dict


def _visits(rng, users, intent):
    """Own visits per channel plus later visits caused by an earlier ad or search."""
    weight = np.ones(C.DAYS)
    weight[53:60] = 2.2                      # Black Week, 23 to 29 November
    weight /= weight.sum()
    parts = []
    for i, ch in enumerate(C.CHANNELS):
        rate, link, *_ = C.PARAMS[ch]
        n = rng.poisson(rate * np.exp(link * intent - link ** 2 / 2))
        uid = np.repeat(np.arange(users), n)
        day = rng.choice(C.DAYS, size=len(uid), p=weight)
        t = day + np.clip(rng.normal(0.66, 0.18, len(uid)), 0.04, 0.95) + rng.uniform(0, 0.015, len(uid))
        parts.append(pd.DataFrame({"user": uid, "ch": i, "root": -1, "t": t}))
    own = pd.concat(parts, ignore_index=True)
    follow = np.array([C.PARAMS[c][4] for c in C.CHANNELS])
    cause = own[rng.random(len(own)) < follow[own.ch]]
    names = list(C.FOLLOW_UP)
    child = rng.choice([C.CHANNELS.index(c) for c in names], size=len(cause), p=list(C.FOLLOW_UP.values()))
    later = pd.DataFrame({"user": cause.user.values, "ch": child, "root": cause.ch.values,
                          "t": cause.t.values + rng.uniform(0.2, 7, len(cause))})
    v = pd.concat([own, later[later.t < C.DAYS - 0.02]], ignore_index=True)
    v = v.sort_values(["user", "t"], kind="stable").reset_index(drop=True)
    v["visit"] = v.index
    return v


def _exposure(v):
    """Lasting ad effect per visit and channel from the same user's previous 14 days."""
    con = duckdb.connect()
    eff = pd.DataFrame({"ch": range(len(C.CHANNELS)), "beta": [C.PARAMS[c][3] for c in C.CHANNELS]})
    con.register("v", v)
    con.register("eff", eff[eff.beta > 0])
    pairs = con.execute("""
        select a.visit, b.ch, sum(e.beta * exp(-(a.t - b.t) / 7)) as x
        from v a join v b on a."user" = b."user" and b.t < a.t and a.t - b.t <= 14
        join eff e on e.ch = b.ch group by 1, 2 order by 1, 2""").df()
    m = np.zeros((len(v), len(C.CHANNELS)))
    m[pairs.visit, pairs.ch] = pairs.x
    return m


def _truth(v, intent, exposure, value, report, boost):
    """Expected net revenue lost in November if a channel were switched off."""
    base = np.array([C.PARAMS[c][2] for c in C.CHANNELS])
    logit = -4.75 + boost + 0.9 * intent[v.user] + base[v.ch] + exposure.sum(axis=1)
    p = 1 / (1 + np.exp(-logit))
    rows = []
    for i, ch in enumerate(C.CHANNELS):
        without = 1 / (1 + np.exp(-(logit - exposure[:, i])))
        without = np.where(v.ch == i, without * C.PARAMS[ch][5], without)
        without = np.where(v.root == i, 0, without)
        rows.append((ch, float(((p - without) * report).sum()) * value))
    return p, pd.DataFrame(rows, columns=["channel", "true_incremental_revenue"])


def simulate(users: int = C.USERS, seed: int = C.SEED, boost: float = 0.0) -> Shop:
    """`boost` lifts conversion so that a very small test shop still has orders."""
    rng = np.random.default_rng(seed)
    planted: dict = {}
    intent = rng.normal(0, 1, users)
    denied = rng.random(users) < 0.17          # no analytics consent
    blocked = rng.random(users) < 0.05         # ad blocker, no events at all
    device = rng.choice(["mobile", "desktop", "tablet"], users, p=[0.72, 0.23, 0.05])

    # catalogue
    brands = [b for _, b, _ in C.RM_CAMPAIGNS] + [f"Brand {c}" for c in "ABCDEFGHIJKLMNOPQR"]
    cats = np.array(["Dresses", "Shoes", "Jeans", "Knitwear", "Jackets", "T-Shirts", "Bags", "Sportswear"])
    ret_rate = dict(zip(cats, [0.58, 0.52, 0.50, 0.40, 0.45, 0.33, 0.22, 0.36]))
    np_ = 480
    products = pd.DataFrame({"product_id": [f"SKU-{i:04d}" for i in range(np_)],
                             "brand": np.array(brands)[np.arange(np_) % len(brands)],
                             "category": cats[rng.integers(0, 8, np_)],
                             "price_gross": np.round(np.exp(rng.normal(3.9, 0.5, np_))) - 0.05})
    products["product_name"] = products.brand + " " + products.category + " " + products.product_id.str[-3:]
    keep = 1 - products.category.map(ret_rate).values
    value = 1.75 * float((products.price_gross * keep).mean()) / (1 + C.VAT)

    v = _visits(rng, users, intent)
    exposure = _exposure(v)
    nov = (v.t >= (C.REPORT_START - C.START).days).values
    p, truth = _truth(v, intent, exposure, value, nov, boost)
    v["order"] = rng.random(len(v)) < p
    v["ts"] = ((v.t + EPOCH_DAY) * DAY_US).astype("int64")
    v["day"] = v.t.astype(int)
    v["sid"] = v.ts // 1_000_000
    n = len(v)

    # sponsored products in November: impressions and clicks per visit
    rm = []
    for cid, brand, cpc in C.RM_CAMPAIGNS:
        imp = v[nov & (rng.random(n) < 0.30)]
        rm.append(pd.DataFrame({"visit": imp.visit.values, "campaign_id": cid, "brand": brand, "cpc": cpc,
                                "click": rng.random(len(imp)) < rng.uniform(0.05, 0.09)}))
    rm = pd.concat(rm, ignore_index=True).merge(v[["visit", "user", "ts", "day"]], on="visit")
    rm["ts"] += rng.integers(8, 40, len(rm)) * 1_000_000

    # orders and items
    o = v[v.order].reset_index(drop=True)
    o["order_id"] = [f"O-{i:06d}" for i in range(1, len(o) + 1)]
    o["order_ts"] = o.ts + rng.integers(400, 1500, len(o)) * 1_000_000
    qty = 1 + rng.binomial(3, 0.25, len(o))
    it = o.loc[o.index.repeat(qty), ["order_id", "user", "order_ts"]].reset_index(drop=True)
    it["line"] = it.groupby("order_id").cumcount() + 1
    pick = rng.integers(0, np_, len(it))
    clicks = rm[rm.click].sort_values("ts")
    last = pd.merge_asof(it.sort_values("order_ts"), clicks[["user", "ts", "brand"]], left_on="order_ts",
                         right_on="ts", by="user", tolerance=14 * DAY_US)
    last = last.sort_values(["order_id", "line"]).reset_index(drop=True)
    it = it.sort_values(["order_id", "line"]).reset_index(drop=True)
    sway = (last.brand.notna() & (last.line == 1)).values & (rng.random(len(it)) < 0.35)
    by_brand = products.groupby("brand").indices
    pick[sway] = [rng.choice(by_brand[b]) for b in last.brand[sway]]
    it["product_id"] = products.product_id.values[pick]
    it["price_gross"] = products.price_gross.values[pick]
    it["returned"] = rng.random(len(it)) > keep[pick]
    order_items = it[["order_id", "line", "product_id", "price_gross", "returned"]]
    gross = it.groupby("order_id").price_gross.sum()
    o["revenue_gross"] = o.order_id.map(gross).round(2)
    orders = pd.DataFrame({"order_id": o.order_id, "order_ts": o.order_ts,
                           "order_date": pd.Timestamp(C.START) + pd.to_timedelta(o.order_ts // DAY_US - EPOCH_DAY, unit="D"),
                           "revenue_gross": o.revenue_gross})
    orders["order_date"] = pd.to_datetime(orders.order_date).dt.date

    # ---- events -------------------------------------------------------------
    ev = []

    def add(visits, name, offset, **cols):
        d = pd.DataFrame({"visit": visits.visit.values, "event_name": name,
                          "ts": visits.ts.values + (offset * 1_000_000).astype("int64")})
        for k, x in cols.items():
            d[k] = x
        ev.append(d)

    add(v, "session_start", np.zeros(n))
    add(v, "page_view", np.ones(n))
    more = v.loc[v.index.repeat(rng.poisson(1.6, n))]
    add(more, "page_view", rng.uniform(5, 380, len(more)))
    looks = v.loc[v.index.repeat(rng.poisson(0.9, n) + v.order.values)]
    add(looks, "view_item", rng.uniform(10, 350, len(looks)), sku=rng.integers(0, np_, len(looks)))
    cart = v[v.order | (rng.random(n) < 0.09)]
    add(cart, "add_to_cart", rng.uniform(355, 370, len(cart)), sku=rng.integers(0, np_, len(cart)))
    chk = cart[cart.order | (rng.random(len(cart)) < 0.35)]
    add(chk, "begin_checkout", rng.uniform(372, 395, len(chk)))
    buy = pd.DataFrame({"visit": o.visit, "event_name": "purchase", "ts": o.order_ts, "order_id": o.order_id,
                        "value": o.revenue_gross})
    # fault 1: payment providers send the shopper back and GA4 opens a new session
    psp = rng.random(len(buy)) < 0.30
    buy["psp"] = np.where(psp, rng.choice(["paypal.com", "klarna.com"], len(buy)), None)
    ev.append(buy)
    back = buy[psp].assign(event_name="session_start", ts=lambda d: d.ts - 2_000_000, order_id=None, value=np.nan)
    ev.append(back)
    # fault 2: reloading the thank-you page repeats the purchase
    dup = buy[rng.random(len(buy)) < 0.025].copy()
    dup["ts"] += rng.integers(5, 600, len(dup)) * 1_000_000
    ev.append(dup)
    for name, part in (("view_promotion", rm), ("select_promotion", rm[rm.click])):
        ev.append(pd.DataFrame({"visit": part.visit, "event_name": name, "campaign_id": part.campaign_id,
                                "ts": part.ts + (2_000_000 if name == "select_promotion" else 0)}))
    e = pd.concat(ev, ignore_index=True)
    e = e.merge(v[["visit", "user", "ch", "sid"]], on="visit")
    e["day"] = e.ts // DAY_US - EPOCH_DAY
    e = e[(e.day < C.DAYS) & ~blocked[e.user]].reset_index(drop=True)
    e["device"] = device[e.user]
    e["denied"] = denied[e.user]
    utm = pd.DataFrame([C.UTM[c] for c in C.CHANNELS], columns=["source", "medium", "campaign"])
    for k in utm:
        e[k] = utm[k].values[e.ch]
    is_psp = e.psp.notna()
    e.loc[is_psp, "source"] = e.psp[is_psp]
    e.loc[is_psp, "medium"] = "referral"
    e.loc[is_psp, "campaign"] = None
    e.loc[is_psp, "sid"] = e.ts[is_psp] // 1_000_000 + 7
    # the reload happens in the session that was opened by the return
    first = e[(e.event_name == "purchase") & is_psp].groupby("order_id").sid.min()
    fix = is_psp & (e.event_name == "purchase")
    e.loc[fix, "sid"] = e.order_id[fix].map(first)
    start_sid = e[fix].drop_duplicates("visit").set_index("visit").sid
    st = is_psp & (e.event_name == "session_start")
    e.loc[st, "sid"] = e.visit[st].map(start_sid)

    # fault 3: Black Week social campaign tagged by hand with its own spelling
    bw = (e.ch == C.CHANNELS.index("Paid Social")) & (e.day >= 50) & ~is_psp
    e.loc[bw, ["source", "medium", "campaign"]] = ["FB", "Paid-Social ", "BlackWeek_Social"]
    # fault 4: a release on 5 and 6 November sends the value in cents
    cents = (e.event_name == "purchase") & e.day.isin([35, 36])
    e.loc[cents, "value"] *= 100
    # fault 5: tablet and desktop events lose the session ID on 12 and 13 November
    lost = e.day.isin([42, 43]) & (e.device != "mobile") & ~e.denied
    e.loc[lost, "sid"] = 0
    e["user_pseudo_id"] = np.where(e.denied, None, (e.user + 10_000_000).astype(str) + ".1790000000")
    e.loc[e.denied, "sid"] = 0
    e["internal"] = False

    # fault 6: office traffic with test orders
    k = max(12, 3000 * users // C.USERS)
    t = np.sort(rng.integers(0, C.DAYS, k) + rng.uniform(0.35, 0.72, k))
    ots = ((t + EPOCH_DAY) * DAY_US).astype("int64")
    office = pd.DataFrame({"ts": ots, "sid": ots // 1_000_000, "day": t.astype(int), "device": "desktop",
                           "denied": False, "internal": True,
                           "user_pseudo_id": (90_000_000 + rng.integers(0, 40, k)).astype(str) + ".1790000000"})
    test = office.sample(12, random_state=seed).assign(event_name="purchase", value=1.0,
                                                       order_id=[f"TEST-{i:02d}" for i in range(12)])
    test["ts"] += 60_000_000
    e = pd.concat([e, office.assign(event_name="session_start"),
                   office.assign(event_name="page_view", ts=office.ts + 1_000_000), test], ignore_index=True)
    e = e.sort_values(["ts", "event_name", "user_pseudo_id"], kind="stable").reset_index(drop=True)
    e["event_id"] = e.index
    # fault 7: some events reach their daily table one or two days late
    late = rng.random(len(e)) < 0.03
    e["arrival_day"] = e.day + np.where(late, rng.integers(1, 3, len(e)), 0)

    event_items = e.loc[e.sku.notna(), ["event_id", "sku"]].astype(int)
    event_items["product_id"] = products.product_id.values[event_items.sku]
    pe = e.loc[(e.event_name == "purchase") & ~e.internal, ["event_id", "order_id"]]
    event_items = pd.concat([event_items[["event_id", "product_id"]],
                             pe.merge(order_items, on="order_id")[["event_id", "product_id"]]])

    # ---- backend side tables --------------------------------------------------
    dates = [(pd.Timestamp(C.START) + pd.Timedelta(days=int(d))).date() for d in range(C.DAYS)]
    spend = v[v.ch >= 3].groupby(["day", "ch"]).size().reset_index(name="clicks")
    spend["channel"] = np.array(C.CHANNELS)[spend.ch]
    spend["spend_eur"] = (spend.clicks * spend.channel.map(C.COST_PER_VISIT)
                          * rng.normal(1, 0.05, len(spend))).round(2)
    spend["spend_date"] = [dates[d] for d in spend.day]
    srv = rm.groupby(["campaign_id", "day"]).agg(impressions=("click", "size"), clicks=("click", "sum")).reset_index()
    # fault 8: the ad server bills repeated clicks for one campaign on three days
    over = (srv.campaign_id == "RM-04") & srv.day.isin([47, 48, 49])
    billed = np.where(over, np.ceil(srv.clicks * 1.6), srv.clicks).astype(int)
    planted["overbilled_clicks"] = int((billed - srv.clicks).sum())
    srv["billed_clicks"] = billed
    srv["served_date"] = [dates[d] for d in srv.day]
    camp = pd.DataFrame(C.RM_CAMPAIGNS, columns=["campaign_id", "brand", "cpc_eur"])

    seen = e[~e.internal & (e.event_name == "purchase")]
    planted |= {
        "duplicate_purchase_events": int(len(seen) - seen.order_id.nunique()),
        "payment_return_sessions": int(((e.event_name == "session_start") & e.psp.notna() & ~e.denied.astype(bool)).sum()),
        "misspelled_social_sessions": int(((e.event_name == "session_start") & (e.source == "FB")
                                           & ~e.denied.astype(bool)).sum()),
        "purchases_in_cents": int(e[(e.event_name == "purchase") & e.day.isin([35, 36]) & ~e.internal]
                                  .order_id.nunique()),
        "events_without_session_id": int(((e.sid == 0) & ~e.denied.astype(bool)).sum()),
        "internal_sessions": k, "test_orders": 12,
        "late_events": int(late.sum()),
        "orders_without_any_event": int(len(orders) - seen.order_id.nunique()),
    }
    cols = ["event_id", "arrival_day", "day", "ts", "event_name", "user_pseudo_id", "sid", "denied", "device",
            "source", "medium", "campaign", "internal", "order_id", "value", "campaign_id"]
    return Shop(e[cols], event_items, orders, order_items, products, spend[["spend_date", "channel", "clicks", "spend_eur"]],
                camp, srv[["served_date", "campaign_id", "impressions", "billed_clicks"]], truth, planted)
