"""Stock cover and seasonal risk from the course's store database.

The course runs PostgreSQL in Docker; here the same tables live in an
in-memory DuckDB, loaded from the course CSVs.
"""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import optimize, stats

HERE = Path(__file__).parent
DATA = HERE / "data"
SQL = HERE / "sql"

# load order follows the foreign keys
TABLES = ["fornecedores", "categorias", "produtos", "clientes", "vendas", "estoque",
          "sazonalidade", "forecast", "reabastecimento", "pedidos"]


def connect(data_dir=DATA):
    con = duckdb.connect()
    con.execute((SQL / "schema.sql").read_text(encoding="utf-8"))
    for table in TABLES:
        path = str(Path(data_dir) / f"dsa_{table}.csv").replace("'", "''")
        con.execute(f"INSERT INTO projeto7.{table} BY NAME SELECT * FROM read_csv('{path}', header = true)")
    return con


def query(con, name):
    return con.execute((SQL / f"{name}.sql").read_text(encoding="utf-8")).df()


def course_rows(con):
    return query(con, "course_query")


def course_prompt(row):
    """The text Projeto7-04-LLM.py sends to the model for one product, same formatting."""
    return (f"ID_Produto {row.id_produto} Nome_Produto {row.nome_produto} Nome_Categoria {row.nome_categoria} "
            f"Nome_Fornecedor {row.nome_fornecedor} Total_Vendido ${row.total_vendido:.2f} "
            f"quantidade_em_estoque {row.quantidade_em_estoque:.2f} temporada {row.temporada} "
            f"quantidade_forecast {row.quantidade_forecast} quantidade_reabastecida {row.quantidade_reabastecida}.")


def product_facts(con):
    """One row per product with sales rate, net stock and days of cover.

    The stock table is not net of sales: for products 1 to 10 the stock equals
    the restock quantity even though there were sales after the restock date.
    net_stock takes those sales out, which only lowers the cover.
    """
    df = query(con, "product_facts")
    for col in ["first_sale", "last_sale", "last_restock", "forecast_date", "season_start", "season_end"]:
        df[col] = pd.to_datetime(df[col])
    df["unit_price"] = df["unit_price"].astype(float)
    df["revenue_recorded"] = df["revenue_recorded"].astype(float)
    df["daily_rate"] = df["units_sold"] / df["window_days"]
    df["net_stock"] = df["stock_on_hand"] - df["sold_after_restock"]
    df["cover_days"] = df["net_stock"] / df["daily_rate"]
    return df


def sale_price_check(con):
    """Each sale against list price times quantity."""
    df = con.execute("""
        SELECT v.id_venda AS sale_id, v.data_venda AS sale_date, p.nome_produto AS product,
               v.quantidade_vendida AS units, p.preco_unitario AS unit_price, v.total_venda AS total
        FROM projeto7.vendas v JOIN projeto7.produtos p USING (id_produto)
        ORDER BY v.id_venda
    """).df()
    df[["unit_price", "total"]] = df[["unit_price", "total"]].astype(float)
    df["list_total"] = (df["units"] * df["unit_price"]).round(2)
    df["ratio"] = df["total"] / df["list_total"]
    df["status"] = np.select([df["ratio"] > 1.005, df["ratio"] < 0.995], ["above list", "below list"], "list price")
    return df


def copied_quantities(facts):
    """Products whose forecast, restock and order quantities are the stock figure again."""
    cols = ["forecast_units", "restocked_units", "ordered_units"]
    out = facts[["product_id", "product", "stock_on_hand"] + cols].copy()
    for col in cols:
        out[f"{col}_is_stock"] = out[col] == out["stock_on_hand"]
    return out


def season_windows(facts):
    """Season windows next to the sales window, with the sales inside and outside the season."""
    rows = []
    for r in facts.dropna(subset=["season"]).itertuples():
        start = max(r.season_start, r.first_sale)
        end = min(r.season_end, r.last_sale)
        overlap = max((end - start).days + 1, 0)
        rows.append({"product_id": r.product_id, "product": r.product, "category": r.category,
                     "season": r.season, "season_start": r.season_start, "season_end": r.season_end,
                     "season_days": (r.season_end - r.season_start).days + 1, "overlap_days": overlap})
    return pd.DataFrame(rows)


def units_in_season(con, product_id, start, end):
    """Units sold inside [start, end] and in the rest of the sales window, with the day counts."""
    sales = con.execute("SELECT data_venda, quantidade_vendida FROM projeto7.vendas WHERE id_produto = ?",
                        [int(product_id)]).df()
    sales["data_venda"] = pd.to_datetime(sales["data_venda"])
    first, last = con.execute("SELECT MIN(data_venda), MAX(data_venda) FROM projeto7.vendas").fetchone()
    first, last = pd.Timestamp(first), pd.Timestamp(last)
    inside = sales["data_venda"].between(start, end)
    days_in = max((min(end, last) - max(start, first)).days + 1, 0)
    days_total = (last - first).days + 1
    return {"units_in": int(sales.loc[inside, "quantidade_vendida"].sum()), "days_in": days_in,
            "units_out": int(sales.loc[~inside, "quantidade_vendida"].sum()), "days_out": days_total - days_in}


def stockout_probability(stock, rate, days_before, season_days, uplift):
    """P(demand until the end of the season > stock), demand Poisson with the season rate times uplift."""
    mu = rate * (days_before + uplift * season_days)
    return stats.poisson.sf(stock, mu)


def breakeven_uplift(stock, rate, days_before, season_days, risk=0.05):
    """Season multiplier at which the stockout probability reaches risk."""
    if stockout_probability(stock, rate, days_before, season_days, 0.0) >= risk:
        return 0.0
    hi = 1.0
    while stockout_probability(stock, rate, days_before, season_days, hi) < risk:
        hi *= 2
    return optimize.brentq(lambda k: stockout_probability(stock, rate, days_before, season_days, k) - risk, 0.0, hi)


def seasonal_risk(facts, risk=0.05):
    """For each product with a season still ahead of the last sale, how large the season would have to be."""
    rows = []
    for r in facts.dropna(subset=["season"]).itertuples():
        if r.season_start <= r.last_sale:
            continue
        days_before = (r.season_start - r.last_sale).days - 1
        season_days = (r.season_end - r.season_start).days + 1
        rows.append({"product_id": r.product_id, "product": r.product, "season": r.season,
                     "net_stock": r.net_stock, "daily_rate": r.daily_rate, "days_before": days_before,
                     "season_days": season_days,
                     "expected_before": r.daily_rate * days_before,
                     "breakeven_uplift": breakeven_uplift(r.net_stock, r.daily_rate, days_before, season_days, risk)})
    return pd.DataFrame(rows)


def excess_stock(facts, target_days=60):
    """Units above target_days of cover at the current rate, valued at list price."""
    out = facts[["product_id", "product", "category", "net_stock", "daily_rate", "cover_days", "unit_price"]].copy()
    out["target_units"] = np.ceil(out["daily_rate"] * target_days).astype(int)
    out["excess_units"] = (out["net_stock"] - out["target_units"]).clip(lower=0)
    out["excess_value"] = out["excess_units"] * out["unit_price"]
    return out
