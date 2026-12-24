"""The course's RFM, reproduced line by line so its numbers can be compared.

It works on the joined rows (order x item x payment x review), not on orders.
"""
import numpy as np
import pandas as pd

LEVELS = [
    "Clientes VIP",
    "Clientes Leais Que Compram com Frequência",
    "Clientes Leais",
    "Clientes Quase Perdidos",
    "Potenciais Clientes Leais",
    "Clientes Que Precisam de Atenção",
    "Clientes Perdidos",
]


def pct_rank_qcut(series, n):
    """The course's dsa_pct_rank_qcut: index of the first edge >= the percentile rank.

    The original applies a lambda row by row; searchsorted gives the same index.
    """
    edges = np.array([float(i) / n for i in range(n + 1)])
    ranks = series.rank(pct=True).to_numpy()
    return pd.Series(np.searchsorted(edges, ranks, side="left"), index=series.index)


def course_rfm(raw):
    """From the course CSV (joined rows), as in the notebook."""
    df = raw.copy()
    df["InvoiceDate"] = pd.to_datetime(pd.to_datetime(df["order_purchase_timestamp"]).dt.date)
    reference = df["InvoiceDate"].max() + pd.Timedelta(days=1)
    agg = df.groupby("customer_unique_id").agg(
        Recency=("InvoiceDate", "max"),
        Frequency=("order_id", "count"),
        Monetary=("payment_value", "sum"),
    )
    agg["Recency"] = (reference - agg["Recency"]).dt.days
    return course_scores(agg)


def course_rfm_from_extract(orders):
    """Same result from the order extract, using the joined_rows and joined_payment columns."""
    day = orders["purchased_at"].dt.normalize()
    reference = day.max() + pd.Timedelta(days=1)
    agg = orders.assign(day=day).groupby("customer").agg(
        Recency=("day", "max"),
        Frequency=("joined_rows", "sum"),
        Monetary=("joined_payment", "sum"),
    )
    agg["Recency"] = (reference - agg["Recency"]).dt.days
    return course_scores(agg)


def course_scores(agg):
    agg = agg.copy()
    agg["R"] = pd.qcut(agg["Recency"], q=4, labels=range(4, 0, -1)).astype(int)
    agg["F"] = pct_rank_qcut(agg["Frequency"], 2)
    agg["M"] = pd.qcut(agg["Monetary"], q=4, labels=range(1, 5)).astype(int)
    agg["Score_RFM"] = agg[["R", "F", "M"]].sum(axis=1)
    agg["Segmento_RFM"] = (agg["R"].astype(str) + agg["F"].astype(str) + agg["M"].astype(str)).astype(int)
    agg["level"] = course_levels(agg)
    agg["level_fixed"] = course_levels(agg, fixed=True)
    return agg


def course_levels(agg, fixed=False):
    """Vectorised `course_level`, same branch order and the same precedence slip."""
    seg, total = agg["Segmento_RFM"], agg["Score_RFM"]
    r, f, m = agg["R"], agg["F"], agg["M"]
    vip = (seg >= 424) | (total >= 9) if fixed else seg >= (424 | (total >= 9).astype(int))
    conditions = [
        vip,
        (total >= 8) & (m == 4),
        (total >= 6) & (f >= 2),
        (total <= 4) & (r == 1),
        (seg >= 221) | (total >= 6),
        ((seg >= 121) & (r == 1)) | (total == 5),
    ]
    return pd.Series(np.select(conditions, LEVELS[:6], default=LEVELS[6]), index=agg.index)


def course_level(row, fixed=False):
    """The course's if/elif chain.

    In the original the first test is `Segmento_RFM >= 424 | (Score_RFM >= 9)`.
    `|` binds tighter than `>=`, so Python reads `Segmento_RFM >= (424 | bool)`,
    i.e. `>= 425` whenever the score is 9 or more. The highest possible segment
    is 424 (score 10), so the VIP branch never runs. `fixed=True` evaluates the
    condition the way it was meant.
    """
    seg, total, r, f, m = row["Segmento_RFM"], row["Score_RFM"], row["R"], row["F"], row["M"]
    vip = (seg >= 424) | (total >= 9) if fixed else seg >= (424 | (total >= 9))
    if vip:
        return LEVELS[0]
    if total >= 8 and m == 4:
        return LEVELS[1]
    if total >= 6 and f >= 2:
        return LEVELS[2]
    if total <= 4 and r == 1:
        return LEVELS[3]
    if seg >= 221 or total >= 6:
        return LEVELS[4]
    if (seg >= 121 and r == 1) or total == 5:
        return LEVELS[5]
    return LEVELS[6]


# Labels the course passes to squarify, in the order it wrote them. The sizes
# come from a groupby, which sorts the segment names alphabetically.
COURSE_TREEMAP_LABELS = [
    "Clientes Leais Que Compram com Frequência",
    "Clientes Quase Perdidos",
    "Clientes Leais",
    "Clientes Que Precisam de Atenção",
    "Potenciais Clientes Leais",
    "Clientes VIP",
]


def treemap_pairs(levels):
    """What the course's treemap shows: (label drawn, segment whose size it has)."""
    sizes = levels.value_counts().sort_index()
    return list(zip(COURSE_TREEMAP_LABELS, sizes.index))
