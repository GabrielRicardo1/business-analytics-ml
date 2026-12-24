# E-commerce data warehouse

**English** · [Português](README.pt-BR.md)

Case studies 1 and 2 of the course: a star schema for an e-commerce site in PostgreSQL, the table loads, and SQL reporting on top of it (queries, views, a materialized view, indexes, a procedure, a function and an audit trigger). The course runs the database in a Docker container; here it runs on a local PostgreSQL 17, and the tests run in CI against a Postgres service container. Notebook text and charts are in Portuguese.

```mermaid
erDiagram
    dim_customer    ||--o{ fact_sales : customer_id
    dim_product     ||--o{ fact_sales : product_id
    dim_distributor ||--o{ fact_sales : distributor_id
    dim_date        ||--o{ fact_sales : date_key
    fact_sales {
        bigint sale_id PK
        int quantity
        numeric unit_price
        numeric discount
        numeric revenue
        numeric freight_cost
    }
    dim_date {
        int date_key PK "yyyymmdd"
        smallint iso_weekday
        boolean is_weekend
    }
```

## What changed from the course material

I ran the original scripts in a separate database before touching anything.

**Model and load (case study 1)**

- The customer's city is drawn with `cities[1 + trunc(random() * (6 - 1))]`, which never reaches the sixth position: Chicago gets no customers.
- Products have a price, but each sale computes revenue as `quantity * random() * 100`. The correlation between product price and the unit price charged was −0.007, and some sales had zero revenue. Here the fact table stores the price charged (list price minus discount) and a `CHECK` makes revenue equal quantity times that price.
- The fact table had no primary key and the load functions only appended rows, so running them again duplicated everything. The load here (`dw.load_synthetic`) replaces the previous one and gives the same data for the same seed.
- The sales load drew each key with `ORDER BY random() LIMIT 1`, a full scan of the dimension per key per sale: 24 s for 10,000 sales. As a single set-based query it takes 1 to 2 s.
- The weekday was stored with `to_char(date, 'Day')`, which pads with spaces (`'Friday   '`). The date dimension now has a `yyyymmdd` key, ISO weekday and `is_weekend`.

![Product price against price charged](figures/price-vs-charged.png)

**Reports (case study 2)**

- `(category = 'Categoria 2' AND price > 350) OR price > 350` is the same set as `price > 350`. Same for the New York query.
- The running total with the default window frame gives two sales on the same day the same value; here it uses `ROWS` with `sale_id` as tiebreaker.
- The materialized view fixes the year at 2024 and keeps only groups above 30,000 in freight. In the original database it came out empty; running a replica of the course's generator a thousand times (`course_replica.py`), it is empty in 14% of runs and never shows more than half the groups. The one here keeps every year and group, with a unique index for `REFRESH ... CONCURRENTLY`.
- The procedure stores customers above 10,000 in revenue, but the smallest customer has hundreds of thousands, so it returns everyone, and each call appends another copy. Here the cutoff is a parameter and each call replaces that date's snapshot.
- The function validates the name against `'Cliente DSA [0-9]+'`: it rejects "Bob Silva", whom the audit script inserts, and accepts `'xCliente DSA 7 anything'`, returning nothing. Here it takes the key and fails if the customer does not exist.
- The audit trigger logged updates that changed nothing and copied columns one by one. Here it stores old and new rows as `jsonb`, fires only when something changes and records who changed it.
- With data that has no weekday effect, ranking weekdays is a lottery: in a thousand runs of the replica each day comes first about 20% of the time.

![Weekday ranking](figures/weekday-noise.png)

**Indexes**

The optimization script creates indexes on the fact table's keys to speed up the freight by country and category query. With 1 million sales the plan for that query is the same with and without them (a sequential scan of the fact table, since it reads a fifth of it). The index helps the single-customer statement, and the materialized view answers the aggregate query without touching the fact table.

| query (1 million sales) | rows examined, without / with indexes | pages read, without / with indexes |
|---|---|---|
| freight by country and category, 2024 | 1 million / 1 million | 10,405 / 10,405 |
| one customer's statement | 1 million / 19,888 | 10,477 / 8,874 |
| reading the materialized view | 50 / 50 | 1 / 1 |

With the index the statement still reads 85% of the pages, because one customer's sales are spread across the table; timings are in the notebook, but they move with the load on the machine: the freight query, with the same plan, ran from 319 to 806 ms within one run.

![Timings with and without indexes](figures/index-timing.png)

## Files

| file | contents |
|---|---|
| `sql/01_schema.sql` | star schema |
| `sql/02_load_synthetic.sql` | synthetic load procedure |
| `sql/03_reports.sql` | reports, each tagged `-- name:` |
| `sql/04_objects.sql` | views, materialized view, procedure, function and audit |
| `warehouse.py` | builds the database, runs reports and times queries |
| `course_replica.py` | the course's generator rewritten in numpy |
| `ecommerce_warehouse.ipynb` | full analysis |
| `test_warehouse.py` | 12 tests against PostgreSQL |

## Running it

Needs a reachable PostgreSQL. The connection comes from `WAREHOUSE_DSN` (default `host=localhost port=5437 dbname=warehouse user=postgres`); the notebook also uses a `warehouse_bench` database for the 1-million-row test.

```
python -m pytest case-studies/ecommerce-warehouse
jupyter lab case-studies/ecommerce-warehouse/ecommerce_warehouse.ipynb
```

Without a database the tests are skipped.
