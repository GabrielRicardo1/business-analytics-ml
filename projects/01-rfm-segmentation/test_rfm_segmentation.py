import numpy as np
import pandas as pd
import pytest

import rfm
import rfm_course


def raw_rows(rows):
    cols = ["order_id", "customer_unique_id", "order_status", "order_purchase_timestamp",
            "order_item_id", "price", "freight_value", "payment_sequential", "payment_value",
            "customer_state"]
    return pd.DataFrame(rows, columns=cols)


def orders(rows):
    df = pd.DataFrame(rows, columns=["order_id", "customer", "status", "purchased_at", "value"])
    df["purchased_at"] = pd.to_datetime(df["purchased_at"])
    df["state"] = "SP"
    return df


def test_order_table_counts_each_payment_once():
    # two items x two payments = four joined rows for one order
    raw = raw_rows([
        ("A", "c1", "delivered", "2018-01-10 10:00", 1, 50.0, 10.0, 1, 100.0, "SP"),
        ("A", "c1", "delivered", "2018-01-10 10:00", 1, 50.0, 10.0, 2, 20.0, "SP"),
        ("A", "c1", "delivered", "2018-01-10 10:00", 2, 50.0, 10.0, 1, 100.0, "SP"),
        ("A", "c1", "delivered", "2018-01-10 10:00", 2, 50.0, 10.0, 2, 20.0, "SP"),
        ("B", "c2", "canceled", "2018-01-11 09:00", 1, 30.0, 5.0, 1, 35.0, "RJ"),
    ])
    table = rfm.order_table(raw).set_index("order_id")
    assert len(table) == 2
    assert table.loc["A", "value"] == 120.0
    assert table.loc["A", "items_value"] == 120.0
    assert raw["payment_value"].sum() == 275.0  # what summing the joined rows gives


def test_extract_codes_customers_in_order_of_first_purchase():
    raw = raw_rows([
        ("B", "zz", "delivered", "2018-02-01 10:00", 1, 10.0, 1.0, 1, 11.0, "SP"),
        ("A", "yy", "delivered", "2018-01-01 10:00", 1, 10.0, 1.0, 1, 11.0, "SP"),
        ("C", "yy", "delivered", "2018-03-01 10:00", 1, 10.0, 1.0, 1, 11.0, "SP"),
    ])
    extract = rfm.make_extract(raw).set_index("order_id")
    assert extract.loc["A", "customer"] == extract.loc["C", "customer"] == 1
    assert extract.loc["B", "customer"] == 2
    assert "customer_unique_id" not in extract.columns


def test_rfm_table_counts_days_and_skips_cancelled_and_future():
    df = orders([
        ("o1", 1, "delivered", "2018-01-01 09:00", 100.0),
        ("o2", 1, "delivered", "2018-01-01 18:00", 50.0),   # same day: same trip
        ("o3", 1, "delivered", "2018-03-01 12:00", 30.0),
        ("o4", 2, "canceled", "2018-03-05 12:00", 999.0),
        ("o5", 2, "delivered", "2018-02-01 12:00", 80.0),
        ("o6", 3, "delivered", "2018-05-01 12:00", 10.0),   # after as_of
    ])
    table = rfm.rfm_table(df, as_of="2018-04-01")
    assert list(table.index) == [1, 2]
    assert table.loc[1, "frequency"] == 2
    assert table.loc[1, "orders"] == 3
    assert table.loc[1, "monetary"] == 180.0
    assert table.loc[1, "recency"] == 31
    assert table.loc[2, "monetary"] == 80.0
    assert table.loc[2, "recency"] == 59


def test_reference_date_is_the_day_after_the_last_purchase():
    df = orders([("o1", 1, "delivered", "2018-08-29 23:59", 1.0)])
    assert rfm.reference_date(df) == pd.Timestamp("2018-08-30")


@pytest.mark.parametrize("recency, repeat, quartile, expected", [
    (180, True, 1, "repeat_active"),
    (181, True, 4, "repeat_lapsing"),
    (365, True, 1, "repeat_lapsing"),
    (90, False, 4, "new_high_value"),
    (90, False, 3, "new"),
    (91, False, 4, "high_value_lapsing"),
    (365, False, 2, "one_time_lapsing"),
    (366, True, 4, "inactive"),
    (700, False, 1, "inactive"),
])
def test_segment_boundaries(recency, repeat, quartile, expected):
    scored = pd.DataFrame({"recency": [recency], "repeat": [repeat], "m_quartile": [quartile]})
    assert rfm.segment(scored).iloc[0] == expected


def test_every_customer_gets_exactly_one_segment():
    rng = np.random.default_rng(0)
    n = 2000
    table = pd.DataFrame({
        "recency": rng.integers(1, 800, n),
        "frequency": rng.choice([1, 1, 1, 2, 3], n),
        "monetary": rng.lognormal(4.5, 1, n),
    })
    scored = rfm.score(table)
    segments = rfm.segment(scored)
    assert (segments != "").all()
    assert set(segments) <= set(rfm.SEGMENTS)
    summary = rfm.segment_summary(scored.assign(segment=segments))
    assert summary["customers"].sum() == n
    assert summary["customers_share"].sum() == pytest.approx(1)


def test_monetary_quartiles_can_come_from_elsewhere():
    table = pd.DataFrame({"recency": [10, 10, 10], "frequency": [1, 1, 1], "monetary": [5.0, 50.0, 500.0]})
    scored = rfm.score(table, monetary_edges=np.array([10.0, 100.0, 400.0]))
    assert list(scored["m_quartile"]) == [1, 2, 4]


def test_backtest_only_counts_purchases_inside_the_window():
    df = orders([
        ("o1", 1, "delivered", "2018-01-10", 10.0),
        ("o2", 2, "delivered", "2018-01-10", 10.0),
        ("o3", 3, "delivered", "2018-01-10", 10.0),
        ("o4", 1, "delivered", "2018-03-15", 10.0),   # inside
        ("o5", 2, "delivered", "2018-09-15", 10.0),   # after the window
        ("o6", 3, "canceled", "2018-04-01", 10.0),    # cancelled
        ("o7", 4, "delivered", "2018-04-01", 10.0),   # new customer, not in the base
    ])
    result = rfm.backtest(df, "2018-03-01", months=6)
    assert list(result.index) == [1, 2, 3]
    assert list(result["bought_again"]) == [True, False, False]
    by_segment = rfm.repurchase_by(result, "segment")
    assert by_segment["buyers"].sum() == 1


def test_auc_rank_formula():
    y = [0, 0, 1, 1]
    assert rfm.auc(y, [1, 2, 3, 4]) == 1
    assert rfm.auc(y, [4, 3, 2, 1]) == 0
    assert rfm.auc(y, [1, 1, 1, 1]) == 0.5
    assert rfm.auc([0, 1, 0, 1], [0.1, 0.4, 0.5, 0.8]) == 0.75


def test_course_vip_branch_never_runs():
    top = pd.Series({"Segmento_RFM": 424, "Score_RFM": 10, "R": 4, "F": 2, "M": 4})
    assert rfm_course.course_level(top) != "Clientes VIP"
    assert rfm_course.course_level(top, fixed=True) == "Clientes VIP"
    for seg in range(111, 425):
        r, f, m = (int(d) for d in str(seg))
        if not (1 <= r <= 4 and 1 <= f <= 2 and 1 <= m <= 4):
            continue
        row = pd.Series({"Segmento_RFM": seg, "Score_RFM": r + f + m, "R": r, "F": f, "M": m})
        assert rfm_course.course_level(row) != "Clientes VIP"


def test_course_treemap_labels_do_not_match_the_sizes():
    levels = pd.Series(["Clientes Leais"] * 3 + ["Clientes Perdidos"] * 2 + ["Potenciais Clientes Leais"])
    pairs = rfm_course.treemap_pairs(levels)
    assert pairs[0] == ("Clientes Leais Que Compram com Frequência", "Clientes Leais")
    assert any(label != size_of for label, size_of in pairs)


def test_course_frequency_counts_rows():
    raw = raw_rows([
        ("A", "c1", "delivered", "2018-01-10 10:00", 1, 50.0, 10.0, 1, 60.0, "SP"),
        ("A", "c1", "delivered", "2018-01-10 10:00", 2, 50.0, 10.0, 1, 60.0, "SP"),
        ("B", "c2", "delivered", "2018-01-11 10:00", 1, 50.0, 10.0, 1, 60.0, "SP"),
    ])
    course = rfm_course.course_rfm(raw)
    assert course.loc["c1", "Frequency"] == 2
    assert course.loc["c1", "Monetary"] == 120.0


@pytest.mark.skipif(not rfm.ORDERS_PATH.exists(), reason="extract not present")
def test_extract_matches_the_numbers_in_the_readme():
    df = rfm.load_orders()
    assert len(df) == 97_255
    assert df["customer"].nunique() == 94_087
    s = rfm.sales(df)
    assert len(s) == 96_804
    table = rfm.rfm_table(df)
    assert len(table) == 93_664
    assert (table["frequency"] >= 2).mean() == pytest.approx(0.0216, abs=5e-4)
    result = rfm.backtest(df, "2018-03-01", months=6)
    assert result["bought_again"].mean() == pytest.approx(0.0118, abs=5e-4)
    rates = rfm.repurchase_by(result, "segment")["rate"]
    assert rates["repeat_active"] > 4 * result["bought_again"].mean()


def test_vectorised_course_levels_match_the_if_chain():
    rows = []
    for r in range(1, 5):
        for f in (1, 2):
            for m in range(1, 5):
                rows.append({"R": r, "F": f, "M": m, "Score_RFM": r + f + m, "Segmento_RFM": int(f"{r}{f}{m}")})
    grid = pd.DataFrame(rows)
    for fixed in (False, True):
        expected = [rfm_course.course_level(row, fixed=fixed) for _, row in grid.iterrows()]
        assert list(rfm_course.course_levels(grid, fixed=fixed)) == expected
    assert "Clientes VIP" not in set(rfm_course.course_levels(grid))


@pytest.mark.skipif(not rfm.ORDERS_PATH.exists(), reason="extract not present")
def test_course_counts_from_the_extract():
    levels = rfm_course.course_rfm_from_extract(rfm.load_orders())["level"].value_counts()
    assert levels["Potenciais Clientes Leais"] == 45_421
    assert levels["Clientes Leais Que Compram com Frequência"] == 14_249
    assert "Clientes VIP" not in levels


def test_pct_rank_qcut_matches_the_course_lambda():
    s = pd.Series([1, 1, 1, 1, 2, 2, 3, 5, 1, 4])
    edges = pd.Series([i / 2 for i in range(3)])
    course = s.rank(pct=1).apply(lambda x: (edges >= x).values.argmax())
    assert list(rfm_course.pct_rank_qcut(s, 2)) == list(course)


@pytest.mark.skipif(not rfm.ORDERS_PATH.exists(), reason="extract not present")
def test_dashboard_data_is_current():
    expected = rfm.dashboard_js(rfm.dashboard_data(rfm.load_orders()))
    assert rfm.DASHBOARD_DATA_PATH.read_text(encoding="utf-8") == expected, "run python rfm.py --dashboard"
