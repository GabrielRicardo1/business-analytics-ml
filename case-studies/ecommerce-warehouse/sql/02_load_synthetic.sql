-- Synthetic data for the warehouse, loaded set-based in one call.
-- Same seed, same data; calling it again replaces the previous load.

CREATE OR REPLACE PROCEDURE dw.load_synthetic(
    n_customers    integer DEFAULT 50,
    n_products     integer DEFAULT 100,
    n_distributors integer DEFAULT 30,
    n_sales        integer DEFAULT 10000,
    first_day      date    DEFAULT '2021-01-01',
    last_day       date    DEFAULT '2025-12-31',
    seed           float8  DEFAULT 0.42
)
LANGUAGE plpgsql
AS $$
DECLARE
    cities    text[] := ARRAY['São Paulo', 'Rio de Janeiro', 'Salvador', 'New York', 'Los Angeles', 'Chicago'];
    countries text[] := ARRAY['Brasil', 'Brasil', 'Brasil', 'EUA', 'EUA', 'EUA'];
    d_cities    text[] := ARRAY['São Paulo', 'Rio de Janeiro', 'New York', 'Los Angeles', 'Lisboa', 'Madrid'];
    d_countries text[] := ARRAY['Brasil', 'Brasil', 'EUA', 'EUA', 'Portugal', 'Espanha'];
    n_days    integer := last_day - first_day + 1;
BEGIN
    -- a parallel plan would change the order random() is called in
    PERFORM set_config('max_parallel_workers_per_gather', '0', true);
    PERFORM setseed(seed);

    -- CASCADE also empties report snapshots, which point to the old customers
    TRUNCATE dw.fact_sales, dw.dim_customer, dw.dim_product, dw.dim_distributor, dw.dim_date
        RESTART IDENTITY CASCADE;
    IF to_regclass('dw.audit_customer') IS NOT NULL THEN
        TRUNCATE dw.audit_customer RESTART IDENTITY;
    END IF;
    -- the audit trigger is for changes after the load, not for the load itself
    ALTER TABLE dw.dim_customer DISABLE TRIGGER USER;

    INSERT INTO dw.dim_date
    SELECT to_char(d, 'YYYYMMDD')::int,
           d,
           extract(day FROM d),
           extract(month FROM d),
           extract(year FROM d),
           extract(quarter FROM d),
           extract(isodow FROM d),
           trim(to_char(d, 'Day')),
           extract(isodow FROM d) >= 6
    FROM generate_series(first_day, last_day, interval '1 day') AS g(d);

    -- floor(random() * n) + 1 gives 1..n with equal chance
    INSERT INTO dw.dim_customer (name, address, city, country)
    SELECT 'Cliente ' || i,
           'Rua ' || chr(65 + floor(random() * 26)::int) || ', ' || (1 + floor(random() * 999)::int),
           cities[k],
           countries[k]
    FROM generate_series(1, n_customers) AS i,
         LATERAL (SELECT 1 + floor(random() * array_length(cities, 1))::int + 0 * i AS k) AS pick;

    ALTER TABLE dw.dim_customer ENABLE TRIGGER USER;

    INSERT INTO dw.dim_product (name, description, list_price, category)
    SELECT 'Produto ' || i,
           'Descrição do produto ' || i,
           round((10 + random() * 990)::numeric, 2),
           'Categoria ' || (i % 5 + 1)
    FROM generate_series(1, n_products) AS i;

    INSERT INTO dw.dim_distributor (name, city, country)
    SELECT 'Distribuidor ' || i,
           d_cities[(i - 1) % array_length(d_cities, 1) + 1],
           d_countries[(i - 1) % array_length(d_cities, 1) + 1]
    FROM generate_series(1, n_distributors) AS i;

    INSERT INTO dw.fact_sales
        (customer_id, product_id, distributor_id, date_key, quantity, unit_price, discount, revenue, freight_cost)
    SELECT s.customer_id, s.product_id, s.distributor_id, s.date_key, s.quantity,
           s.unit_price, s.discount,
           round(s.quantity * s.unit_price, 2),
           round(s.quantity * s.unit_price * s.freight_rate, 2)
    FROM (
        SELECT r.*,
               round(p.list_price * (1 - r.discount), 2) AS unit_price
        FROM (
            SELECT 1 + floor(random() * n_customers)::int    AS customer_id,
                   1 + floor(random() * n_products)::int     AS product_id,
                   1 + floor(random() * n_distributors)::int AS distributor_id,
                   to_char(first_day + floor(random() * n_days)::int, 'YYYYMMDD')::int AS date_key,
                   1 + floor(random() * 100)::int            AS quantity,
                   (ARRAY[0, 0, 0.05, 0.10, 0.15])[1 + floor(random() * 5)::int]::numeric(4, 3) AS discount,
                   (random() * 0.1)::numeric                 AS freight_rate,
                   i
            FROM generate_series(1, n_sales) AS i
        ) AS r
        JOIN dw.dim_product AS p USING (product_id)
        ORDER BY r.i
    ) AS s;

    ANALYZE dw.dim_date, dw.dim_customer, dw.dim_product, dw.dim_distributor, dw.fact_sales;
END;
$$;
