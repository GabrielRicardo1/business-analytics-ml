import duckdb
import pandas as pd
import pytest

import seasonal_demand as sd


@pytest.fixture
def con():
    c = sd.connect()
    yield c
    c.close()


@pytest.fixture
def facts(con):
    return sd.product_facts(con)


def test_every_csv_row_is_loaded(con):
    expected = {"fornecedores": 5, "categorias": 5, "produtos": 20, "clientes": 25, "vendas": 50,
                "estoque": 20, "sazonalidade": 4, "forecast": 15, "reabastecimento": 10, "pedidos": 15}
    for table, n in expected.items():
        assert con.execute(f"SELECT COUNT(*) FROM projeto7.{table}").fetchone()[0] == n


def test_foreign_keys_are_enforced(con):
    with pytest.raises(duckdb.ConstraintException):
        con.execute("INSERT INTO projeto7.vendas VALUES (999, 99, 1, DATE '2024-03-06', 1, 10.0)")


def test_course_query_keeps_two_categories_and_formats_units_as_dollars(con):
    rows = sd.course_rows(con)
    assert rows["id_produto"].tolist() == [1, 2, 3, 4, 5, 11, 12, 13, 14, 15]
    prompt = sd.course_prompt(next(rows.itertuples()))
    assert "Total_Vendido $3.00" in prompt
    assert "quantidade_em_estoque 50.00" in prompt


def test_course_query_repeats_products_and_double_counts_sales(con, facts):
    con.execute("INSERT INTO projeto7.reabastecimento VALUES (11, 1, DATE '2024-02-20', 10)")
    con.execute("INSERT INTO projeto7.sazonalidade VALUES (5, 15, 'Dia dos Pais', DATE '2024-08-05', DATE '2024-08-12')")
    course = sd.course_rows(con)
    assert (course["id_produto"] == 1).sum() == 2
    assert course.loc[course["id_produto"] == 15, "total_vendido"].tolist() == [18]
    fixed = sd.product_facts(con).set_index("product_id")
    assert fixed.loc[1, "units_sold"] == 3 and fixed.loc[15, "units_sold"] == 9
    assert facts.set_index("product_id").loc[15, "units_sold"] == 9


def test_facts_window_and_net_stock(con, facts):
    assert len(facts) == 20
    assert (facts["window_days"] == 51).all()
    assert facts["units_sold"].sum() == con.execute("SELECT SUM(quantidade_vendida) FROM projeto7.vendas").fetchone()[0]
    smartphone = facts.set_index("product_id").loc[1]
    assert smartphone["stock_on_hand"] == 50 and smartphone["sold_after_restock"] == 3
    assert smartphone["net_stock"] == 47


def test_no_product_is_close_to_running_out(facts):
    assert facts["cover_days"].min() == pytest.approx(250.14, abs=0.01)
    assert facts.loc[facts["cover_days"].idxmin(), "product"] == "Óleo de Cozinha 900ml"


def test_forecast_restock_and_orders_repeat_the_stock(facts):
    c = sd.copied_quantities(facts)
    has = c.dropna(subset=["forecast_units"])
    assert len(has) == 15 and has["forecast_units_is_stock"].all()
    assert c.dropna(subset=["restocked_units"])["restocked_units_is_stock"].all()
    ordered = c.dropna(subset=["ordered_units"])
    assert ordered.loc[~ordered["ordered_units_is_stock"], "product_id"].tolist() == [14]


def test_sale_totals_against_list_price(con):
    s = sd.sale_price_check(con)
    assert s["status"].value_counts().to_dict() == {"below list": 28, "above list": 15, "list price": 7}
    assert s.set_index("sale_id").loc[10, "ratio"] > 30


def test_breakeven_uplift_hits_the_risk():
    k = sd.breakeven_uplift(50, 0.1, 30, 10, risk=0.05)
    assert sd.stockout_probability(50, 0.1, 30, 10, k) == pytest.approx(0.05, abs=1e-6)
    assert sd.stockout_probability(50, 0.1, 30, 10, k / 2) < 0.05
    assert sd.breakeven_uplift(1, 5.0, 30, 10) == 0.0


def test_seasonal_risk_for_seasons_ahead(facts):
    r = sd.seasonal_risk(facts).set_index("product")
    assert set(r.index) == {"Smartphone", "Arroz 5kg", "Meias 3 pares"}
    assert r.loc["Smartphone", "breakeven_uplift"] == pytest.approx(35.8, abs=0.1)
    assert r.loc["Arroz 5kg", "breakeven_uplift"] == pytest.approx(6.7, abs=0.1)


def test_only_one_season_overlaps_the_sales(con, facts):
    w = sd.season_windows(facts).set_index("product")
    assert w.loc[w["overlap_days"] > 0].index.tolist() == ["Ursinho de Pelúcia"]
    assert w.loc["Ursinho de Pelúcia", "overlap_days"] == 27
    split = sd.units_in_season(con, 19, pd.Timestamp("2024-01-10"), pd.Timestamp("2024-02-10"))
    assert split == {"units_in": 3, "days_in": 27, "units_out": 3, "days_out": 24}


def test_excess_over_sixty_days(facts):
    e = sd.excess_stock(facts, target_days=60)
    assert (e["excess_units"] > 0).all()
    assert e["excess_value"].sum() == pytest.approx(207605.53, abs=0.01)
