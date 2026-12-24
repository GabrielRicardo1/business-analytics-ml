import psycopg
import pytest

import warehouse as wh


@pytest.fixture(scope="module")
def conn():
    try:
        c = wh.connect()
    except psycopg.OperationalError:
        pytest.skip("no PostgreSQL at WAREHOUSE_DSN")
    wh.build(c)
    yield c
    c.close()


def count(conn, sql, params=None):
    return conn.execute(sql, params).fetchone()[0]


def test_every_city_gets_customers(conn):
    # the course draws index 1 + trunc(random() * (n - 1)), so the last city never shows up
    wh.load(conn, n_customers=600)
    assert count(conn, "SELECT count(DISTINCT city) FROM dw.dim_customer") == 6
    wh.load(conn)


def test_same_seed_same_data(conn):
    first = count(conn, "SELECT sum(revenue) FROM dw.fact_sales")
    wh.load(conn)
    assert count(conn, "SELECT sum(revenue) FROM dw.fact_sales") == first
    wh.load(conn, seed=0.7)
    assert count(conn, "SELECT sum(revenue) FROM dw.fact_sales") != first
    wh.load(conn)


def test_reload_replaces_instead_of_appending(conn):
    wh.load(conn)
    assert count(conn, "SELECT count(*) FROM dw.fact_sales") == 10_000
    assert count(conn, "SELECT count(*) FROM dw.dim_customer") == 50
    assert count(conn, "SELECT min(customer_id) FROM dw.dim_customer") == 1


def test_revenue_follows_product_price(conn):
    bad = count(conn, """
        SELECT count(*) FROM dw.fact_sales f JOIN dw.dim_product p USING (product_id)
        WHERE f.unit_price <> round(p.list_price * (1 - f.discount), 2)
           OR f.revenue <> round(f.quantity * f.unit_price, 2)
    """)
    assert bad == 0


def test_dates_cover_range_with_iso_weekday(conn):
    assert count(conn, "SELECT count(*) FROM dw.dim_date") == 1826
    assert count(conn, "SELECT count(*) FROM dw.dim_date WHERE weekday_name <> trim(weekday_name)") == 0
    assert count(conn, "SELECT weekday_name FROM dw.dim_date WHERE full_date = '2024-12-25'") == "Wednesday"
    assert count(conn, "SELECT count(*) FROM dw.dim_date WHERE is_weekend") == 522


def test_course_price_predicate_is_just_price(conn):
    a = count(conn, """SELECT count(*) FROM dw.dim_product
                       WHERE (category = 'Categoria 2' AND list_price > 350) OR list_price > 350""")
    b = len(wh.report(conn, "products_over_price", min_price=350))
    assert a == b


def test_reports_run(conn):
    params = {"products_over_price": {"min_price": 350}, "freight_by_country_category": {"year": 2024},
              "running_revenue": {"customer_id": 1}}
    for name in wh.reports():
        df = wh.report(conn, name, **params.get(name, {}))
        assert len(df) > 0, name


def test_running_total_has_no_ties(conn):
    df = wh.report(conn, "running_revenue", customer_id=1)
    assert df["running_revenue"].is_monotonic_increasing
    assert df["running_revenue"].is_unique
    assert df["running_revenue"].iloc[-1] == df["revenue"].sum()


def test_report_procedure_is_idempotent(conn):
    for _ in range(2):
        conn.execute("CALL dw.sp_report_customer_revenue(%s, '2025-12-31')", (4_500_000,))
    n = count(conn, "SELECT count(*) FROM dw.report_customer_revenue WHERE snapshot_date = '2025-12-31'")
    expected = count(conn, "SELECT count(*) FROM dw.vw_customer_revenue WHERE revenue > 4500000")
    assert 0 < n == expected < 50


def test_function_checks_existence_not_name_pattern(conn):
    cid = count(conn, """INSERT INTO dw.dim_customer (name, address, city, country)
                         VALUES ('Bob Silva', 'Rua JP, 10', 'São Paulo', 'Brasil') RETURNING customer_id""")
    assert wh.query(conn, "SELECT * FROM dw.fn_customer_category_sales(%s)", (cid,)).empty
    with pytest.raises(psycopg.errors.NoDataFound):
        conn.execute("SELECT * FROM dw.fn_customer_category_sales(99999)")
    conn.execute("DELETE FROM dw.dim_customer WHERE customer_id = %s", (cid,))


def test_audit_skips_noop_updates(conn):
    conn.execute("TRUNCATE dw.audit_customer")
    cid = count(conn, """INSERT INTO dw.dim_customer (name, address, city, country)
                         VALUES ('Ana', 'Rua A, 1', 'Salvador', 'Brasil') RETURNING customer_id""")
    conn.execute("UPDATE dw.dim_customer SET city = city WHERE customer_id = %s", (cid,))
    conn.execute("UPDATE dw.dim_customer SET address = 'Rua B, 2' WHERE customer_id = %s", (cid,))
    conn.execute("DELETE FROM dw.dim_customer WHERE customer_id = %s", (cid,))
    log = wh.query(conn, "SELECT operation, old_row->>'address' AS old, new_row->>'address' AS new "
                         "FROM dw.audit_customer ORDER BY audit_id")
    assert log["operation"].tolist() == ["I", "U", "D"]
    assert log.loc[1, ["old", "new"]].tolist() == ["Rua A, 1", "Rua B, 2"]


def test_materialized_view_keeps_every_group(conn):
    wh.load(conn)
    groups = count(conn, "SELECT count(*) FROM dw.mv_freight_country_category")
    assert groups == 5 * 2 * 5  # years x countries x categories
    conn.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY dw.mv_freight_country_category")
