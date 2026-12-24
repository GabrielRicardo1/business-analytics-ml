"""RFM on the Olist orders, computed at the order level.

The course dataset is a join of orders, items, payments and reviews, so one
order can appear in up to 63 rows. Everything here starts from `order_table`,
which collapses it back to one row per order.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ORDERS_PATH = HERE / "data" / "orders.csv.gz"

RAW_COLUMNS = [
    "order_id", "customer_unique_id", "order_status", "order_purchase_timestamp",
    "order_item_id", "price", "freight_value", "payment_sequential", "payment_value",
    "customer_state",
]

# Orders that never turned into a sale.
DROPPED_STATUSES = {"canceled", "unavailable"}

# Recency bands in days. Among customers who came back on a different day,
# half did so within 69 days and 90% within 281.
RECENCY_BINS = [0, 90, 180, 365, np.inf]
RECENCY_LABELS = ["0-90", "91-180", "181-365", "365+"]

SEGMENTS = [
    "repeat_active",
    "repeat_lapsing",
    "new_high_value",
    "new",
    "high_value_lapsing",
    "one_time_lapsing",
    "inactive",
]


def load_raw(path):
    """Read only the columns the analysis needs from the course CSV."""
    return pd.read_csv(path, usecols=RAW_COLUMNS)


def order_table(raw):
    """One row per order: customer, purchase time, status, state and value.

    `payment_value` repeats once per item and per review, so it is summed over
    distinct payment_sequential values. `items_value` (price + freight over
    distinct items) is kept as a cross-check.
    """
    payments = (raw.drop_duplicates(["order_id", "payment_sequential"])
                   .groupby("order_id")["payment_value"].sum())
    items = raw.drop_duplicates(["order_id", "order_item_id"])
    items_value = (items["price"] + items["freight_value"]).groupby(items["order_id"]).sum()

    orders = (raw.drop_duplicates("order_id")
                 .set_index("order_id")[["customer_unique_id", "order_status",
                                         "order_purchase_timestamp", "customer_state"]]
                 .rename(columns={"order_status": "status",
                                  "order_purchase_timestamp": "purchased_at",
                                  "customer_state": "state"}))
    orders["purchased_at"] = pd.to_datetime(orders["purchased_at"])
    orders["value"] = payments.round(2)
    orders["items_value"] = items_value.round(2)
    # what the course sees for the same order: how many joined rows, and the
    # sum of payment_value over them
    grouped = raw.groupby("order_id")["payment_value"]
    orders["joined_rows"] = grouped.size()
    orders["joined_payment"] = grouped.sum().round(2)
    return orders.sort_values("purchased_at").reset_index()


def make_extract(raw):
    """Order table with the hashed customer id swapped for a short integer."""
    orders = order_table(raw)
    first_seen = orders.drop_duplicates("customer_unique_id")["customer_unique_id"]
    codes = pd.Series(np.arange(1, len(first_seen) + 1), index=first_seen.values)
    orders.insert(1, "customer", orders["customer_unique_id"].map(codes))
    return orders.drop(columns="customer_unique_id")


def load_orders(path=ORDERS_PATH):
    return pd.read_csv(path, parse_dates=["purchased_at"])


def sales(orders):
    """Orders that count as a purchase."""
    return orders[~orders["status"].isin(DROPPED_STATUSES)]


def reference_date(orders):
    """Day after the last purchase, as in the course."""
    return orders["purchased_at"].max().normalize() + pd.Timedelta(days=1)


def rfm_table(orders, as_of=None):
    """Recency, frequency and monetary value per customer, using orders before `as_of`.

    Frequency counts distinct purchase days: 30% of the second orders in the
    base were placed on the same day as the first, which is one shopping trip
    split across sellers, not a customer coming back.
    """
    orders = sales(orders)
    if as_of is None:
        as_of = reference_date(orders)
    as_of = pd.Timestamp(as_of)
    past = orders[orders["purchased_at"] < as_of]
    day = past["purchased_at"].dt.normalize()

    table = past.assign(day=day).groupby("customer").agg(
        last_purchase=("day", "max"),
        frequency=("day", "nunique"),
        orders=("order_id", "size"),
        monetary=("value", "sum"),
        state=("state", "last"),
    )
    table["recency"] = (as_of.normalize() - table["last_purchase"]).dt.days
    return table[["recency", "frequency", "orders", "monetary", "state"]]


def score(table, monetary_edges=None):
    """R band, F flag and M quartile.

    `monetary_edges` lets a backtest reuse quartiles computed elsewhere; by
    default they come from the table itself.
    """
    out = table.copy()
    out["r_band"] = pd.cut(out["recency"], RECENCY_BINS, labels=RECENCY_LABELS, right=True)
    out["repeat"] = out["frequency"] >= 2
    if monetary_edges is None:
        monetary_edges = monetary_quartile_edges(out["monetary"])
    out["m_quartile"] = np.searchsorted(monetary_edges, out["monetary"], side="right") + 1
    return out


def monetary_quartile_edges(monetary):
    return np.quantile(monetary, [0.25, 0.5, 0.75])


def segment(scored):
    """Seven segments from a rule table. Every customer falls in exactly one."""
    r = scored["recency"]
    repeat = scored["repeat"]
    top = scored["m_quartile"] == 4
    conditions = [
        repeat & (r <= 180),
        repeat & (r > 180) & (r <= 365),
        ~repeat & (r <= 90) & top,
        ~repeat & (r <= 90) & ~top,
        ~repeat & (r > 90) & (r <= 365) & top,
        ~repeat & (r > 90) & (r <= 365) & ~top,
        r > 365,
    ]
    return pd.Series(np.select(conditions, SEGMENTS, default=""), index=scored.index, name="segment")


def segment_summary(segmented):
    """Size, value and averages per segment, in SEGMENTS order."""
    g = segmented.groupby("segment")
    summary = pd.DataFrame({
        "customers": g.size(),
        "revenue": g["monetary"].sum(),
        "recency_mean": g["recency"].mean(),
        "frequency_mean": g["frequency"].mean(),
        "monetary_mean": g["monetary"].mean(),
    }).reindex(SEGMENTS)
    summary["customers_share"] = summary["customers"] / summary["customers"].sum()
    summary["revenue_share"] = summary["revenue"] / summary["revenue"].sum()
    return summary


def backtest(orders, cutoff, months=6):
    """Segments as of `cutoff`, and whether each customer bought again in the next `months`."""
    cutoff = pd.Timestamp(cutoff)
    end = cutoff + pd.DateOffset(months=months)
    scored = score(rfm_table(orders, as_of=cutoff))
    scored["segment"] = segment(scored)
    s = sales(orders)
    future = s[(s["purchased_at"] >= cutoff) & (s["purchased_at"] < end)]
    scored["bought_again"] = scored.index.isin(future["customer"])
    return scored


def repurchase_by(scored, column):
    g = scored.groupby(column, observed=True)["bought_again"]
    out = pd.DataFrame({"customers": g.size(), "buyers": g.sum(), "rate": g.mean()})
    out["lift"] = out["rate"] / scored["bought_again"].mean()
    return out


def auc(y, score_values):
    """ROC AUC by the rank formula (ties count half), so tests need no sklearn."""
    y = np.asarray(y, dtype=bool)
    ranks = pd.Series(np.asarray(score_values, dtype=float)).rank().to_numpy()
    n_pos, n_neg = y.sum(), (~y).sum()
    return (ranks[y].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


REGIONS = {
    "N": ["AC", "AM", "AP", "PA", "RO", "RR", "TO"],
    "NE": ["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"],
    "CO": ["DF", "GO", "MS", "MT"],
    "SE": ["ES", "MG", "RJ", "SP"],
    "S": ["PR", "RS", "SC"],
}
STATE_REGION = {uf: region for region, ufs in REGIONS.items() for uf in ufs}

BACKTEST_CUTOFFS = ["2017-09-01", "2018-02-01", "2018-03-01"]
DASHBOARD_DATA_PATH = HERE / "dashboard" / "data.js"


def dashboard_data(orders):
    """Aggregates the dashboard needs, small enough to ship as one JS file."""
    scored = score(rfm_table(orders))
    scored["segment"] = segment(scored)
    scored["region"] = scored["state"].map(STATE_REGION)
    cells = (scored.groupby(["segment", "region", "r_band", "repeat", "m_quartile"], observed=True)
                   .agg(customers=("monetary", "size"), revenue=("monetary", "sum"),
                        recency=("recency", "sum"), frequency=("frequency", "sum"))
                   .reset_index())
    backtests = []
    for cutoff in BACKTEST_CUTOFFS:
        result = backtest(orders, cutoff, months=6)
        result["region"] = result["state"].map(STATE_REGION)
        g = result.groupby(["segment", "region"])["bought_again"].agg(["size", "sum"]).reset_index()
        backtests.append({
            "cutoff": cutoff,
            "rows": [[r.segment, r.region, int(r.size), int(r.sum)] for r in g.itertuples()],
        })
    s = sales(orders)
    return {
        "reference": str(reference_date(orders).date()),
        "first": str(s["purchased_at"].min().date()),
        "last": str(s["purchased_at"].max().date()),
        "orders": int(len(s)),
        "monetary_edges": [round(float(x), 2) for x in monetary_quartile_edges(scored["monetary"])],
        "segments": SEGMENTS,
        "r_bands": RECENCY_LABELS,
        "cells": [[c.segment, c.region, c.r_band, bool(c.repeat), int(c.m_quartile), int(c.customers),
                   round(float(c.revenue), 2), int(c.recency), int(c.frequency)]
                  for c in cells.itertuples()],
        "backtests": backtests,
    }


def dashboard_js(data):
    import json

    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return ("// Generated by `python rfm.py --dashboard` from data/orders.csv.gz. Do not edit.\n"
            f"window.RFM_DATA = {body};\n")


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--dashboard"]:
        DASHBOARD_DATA_PATH.write_text(dashboard_js(dashboard_data(load_orders())), encoding="utf-8", newline="\n")
        print(f"-> {DASHBOARD_DATA_PATH}")
    elif len(sys.argv) == 2:
        extract = make_extract(load_raw(sys.argv[1]))
        ORDERS_PATH.parent.mkdir(exist_ok=True)
        extract.to_csv(ORDERS_PATH, index=False, compression={"method": "gzip", "mtime": 0})
        print(f"{len(extract):,} orders -> {ORDERS_PATH}")
    else:
        sys.exit("usage: python rfm.py <course dataset.csv>   |   python rfm.py --dashboard")
