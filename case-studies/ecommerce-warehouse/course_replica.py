"""The course's data generator rewritten in numpy, to rerun it many times.

Same draws as the PL/pgSQL functions of the case study: 50 customers with
city index 1 + trunc(random() * (6 - 1)), 100 products with category
i % 5 + 1 and price random() * 1000, 30 distributors, dates from 2021 to
2025, and 10,000 sales that pick each dimension row uniformly
(ORDER BY random() LIMIT 1), quantity trunc(random() * 100 + 1), revenue
quantity * random() * 100 and freight revenue * random() * 0.1.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CITIES = ["São Paulo", "Rio de Janeiro", "Salvador", "New York", "Los Angeles", "Chicago"]
COUNTRIES = ["Brasil", "Brasil", "Brasil", "EUA", "EUA", "EUA"]
DATES = pd.date_range("2021-01-01", "2025-12-31", freq="D")


def course_city_index(u: np.ndarray, n_cities: int = len(CITIES)) -> np.ndarray:
    """0-based city index from the course's expression 1 + trunc(u * (n - 1))."""
    return np.trunc(u * (n_cities - 1)).astype(int)


def simulate(seed: int, n_customers: int = 50, n_products: int = 100, n_sales: int = 10_000) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    city = course_city_index(rng.random(n_customers))
    country = np.array(COUNTRIES)[city]
    category = np.arange(1, n_products + 1) % 5 + 1
    list_price = np.round(rng.random(n_products) * 1000, 2)

    cust = rng.integers(0, n_customers, n_sales)
    prod = rng.integers(0, n_products, n_sales)
    day = DATES[rng.integers(0, len(DATES), n_sales)]
    qty = np.trunc(rng.random(n_sales) * 100 + 1)
    revenue = np.round(qty * rng.random(n_sales) * 100, 2)
    freight = np.round(revenue * rng.random(n_sales) * 0.1, 2)
    return pd.DataFrame({
        "customer": cust, "country": country[cust], "category": category[prod], "list_price": list_price[prod],
        "year": day.year, "weekday": day.isocalendar().day.to_numpy(),
        "quantity": qty, "revenue": revenue, "freight": freight,
    })


def materialized_view(df: pd.DataFrame, year: int = 2024, min_freight: float = 30_000) -> pd.DataFrame:
    """The course's mv_vendas_frete_cliente_categoria: one year, groups above a freight cutoff."""
    g = df[df.year == year].groupby(["country", "category"])["freight"].sum()
    return g[g > min_freight].reset_index()


def weekday_ranking(df: pd.DataFrame) -> pd.Series:
    """Average revenue per weekday (Mon-Fri), highest first, as the course's report orders it."""
    return df[df.weekday <= 5].groupby("weekday")["revenue"].mean().sort_values(ascending=False)
