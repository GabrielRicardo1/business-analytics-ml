"""Build the e-commerce warehouse in PostgreSQL and run its reports.

Connection string comes from WAREHOUSE_DSN; the default points to a local
server on port 5437, the same port the course uses for its container.
"""
from __future__ import annotations

import os
import re
import statistics
from pathlib import Path

import pandas as pd
import psycopg

SQL_DIR = Path(__file__).parent / "sql"
DEFAULT_DSN = "host=localhost port=5437 dbname=warehouse user=postgres"
DEFAULT_BENCH_DSN = "host=localhost port=5437 dbname=warehouse_bench user=postgres"
BUILD_FILES = ["01_schema.sql", "02_load_synthetic.sql", "04_objects.sql"]


def dsn() -> str:
    return os.environ.get("WAREHOUSE_DSN", DEFAULT_DSN)


def bench_dsn() -> str:
    """Separate database for the 1M-row benchmark, so the main one keeps 10k rows."""
    return os.environ.get("WAREHOUSE_BENCH_DSN", DEFAULT_BENCH_DSN)


def connect(conninfo: str | None = None, autocommit: bool = True) -> psycopg.Connection:
    return psycopg.connect(conninfo or dsn(), autocommit=autocommit, client_encoding="utf8")


def run_file(conn: psycopg.Connection, name: str) -> None:
    conn.execute((SQL_DIR / name).read_text(encoding="utf-8"))


def load(conn: psycopg.Connection, **params) -> None:
    """Call dw.load_synthetic with keyword arguments (n_sales=..., seed=...)."""
    if params:
        args = ", ".join(f"{k} => %({k})s" for k in params)
        conn.execute(f"CALL dw.load_synthetic({args})", params)
    else:
        conn.execute("CALL dw.load_synthetic()")
    conn.execute("REFRESH MATERIALIZED VIEW dw.mv_freight_country_category")


def build(conn: psycopg.Connection, **params) -> None:
    """Schema, loader, objects and data, from scratch."""
    conn.execute("SET client_min_messages = warning")
    for name in BUILD_FILES:
        run_file(conn, name)
    load(conn, **params)


def reports() -> dict[str, str]:
    """Queries in 03_reports.sql, keyed by their '-- name:' line."""
    text = (SQL_DIR / "03_reports.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def query(conn: psycopg.Connection, sql: str, params: dict | None = None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def report(conn: psycopg.Connection, name: str, **params) -> pd.DataFrame:
    return query(conn, reports()[name], params or None)


def timed(conn: psycopg.Connection, sql: str, params: dict | None = None, repeat: int = 7,
          keep: bool = False) -> float | list[float]:
    """Server-side execution time in ms from EXPLAIN ANALYZE: the median of
    `repeat` runs, or every run when keep=True."""
    times = []
    for _ in range(repeat):
        plan = conn.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql, params).fetchone()[0]
        times.append(plan[0]["Execution Time"])
    return times if keep else statistics.median(times)


def io_counts(conn: psycopg.Connection, sql: str, table: str, params: dict | None = None) -> dict:
    """Pages of 8 kB the whole query touched (shared hit + read, parallel workers
    included) and rows of `table` it examined, including the ones a filter or a
    recheck threw away. Unlike time, neither moves with the load on the machine."""
    plan = conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, params).fetchone()[0][0]["Plan"]
    rows, stack = 0, [plan]
    while stack:
        node = stack.pop()
        if node.get("Relation Name") == table:
            per_loop = (node["Actual Rows"] + node.get("Rows Removed by Filter", 0)
                        + node.get("Rows Removed by Index Recheck", 0))
            rows += per_loop * node["Actual Loops"]
        stack.extend(node.get("Plans", []))
    return {"pages": plan["Shared Hit Blocks"] + plan["Shared Read Blocks"], "rows": round(rows)}


def plan_nodes(conn: psycopg.Connection, sql: str, params: dict | None = None) -> list[str]:
    """Node types of the chosen plan, e.g. ['Sort', 'Hash Join', 'Seq Scan', ...]."""
    plan = conn.execute("EXPLAIN (FORMAT JSON) " + sql, params).fetchone()[0][0]["Plan"]
    out, stack = [], [plan]
    while stack:
        node = stack.pop()
        out.append(node["Node Type"] + (f" on {node['Relation Name']}" if "Relation Name" in node else ""))
        stack.extend(node.get("Plans", []))
    return out


FK_INDEXES = {
    "ix_sales_customer": "customer_id",
    "ix_sales_product": "product_id",
    "ix_sales_distributor": "distributor_id",
    "ix_sales_date": "date_key",
}


def set_fk_indexes(conn: psycopg.Connection, on: bool) -> None:
    for name, col in FK_INDEXES.items():
        if on:
            conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON dw.fact_sales ({col})")
        else:
            conn.execute(f"DROP INDEX IF EXISTS dw.{name}")
    conn.execute("ANALYZE dw.fact_sales")
