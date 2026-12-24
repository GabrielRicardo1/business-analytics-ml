-- Views, materialized view, report procedure, function and audit trigger.
-- Re-runnable after 01_schema.sql.

-- Every customer with its revenue and a flag, instead of a view that
-- already filters and sorts (ORDER BY inside a view is not guaranteed
-- to survive the outer query anyway).
CREATE OR REPLACE VIEW dw.vw_customer_revenue AS
WITH per_customer AS (
    SELECT c.customer_id, c.name, c.city, c.country,
           coalesce(sum(f.revenue), 0) AS revenue,
           count(f.sale_id)            AS order_lines
    FROM dw.dim_customer AS c
    LEFT JOIN dw.fact_sales AS f USING (customer_id)
    GROUP BY c.customer_id
)
SELECT *, revenue > avg(revenue) OVER () AS above_average
FROM per_customer;

-- Freight and units for every year, country and category. The course's
-- version fixes the year at 2024 and keeps only groups above 30,000,
-- which with its own data leaves the view empty. Filters belong in the
-- query that reads it.
DROP MATERIALIZED VIEW IF EXISTS dw.mv_freight_country_category;
CREATE MATERIALIZED VIEW dw.mv_freight_country_category AS
SELECT d.year, c.country, p.category,
       sum(f.quantity)     AS units,
       sum(f.revenue)      AS revenue,
       sum(f.freight_cost) AS freight_cost,
       count(*)            AS order_lines
FROM dw.fact_sales AS f
JOIN dw.dim_customer AS c USING (customer_id)
JOIN dw.dim_product  AS p USING (product_id)
JOIN dw.dim_date     AS d USING (date_key)
GROUP BY d.year, c.country, p.category;

-- a unique index is what allows REFRESH ... CONCURRENTLY
CREATE UNIQUE INDEX ON dw.mv_freight_country_category (year, country, category);

-- Report snapshot: one row per customer per snapshot date. Running the
-- procedure twice for the same date replaces the snapshot instead of
-- appending a second copy.
CREATE TABLE IF NOT EXISTS dw.report_customer_revenue (
    snapshot_date date          NOT NULL,
    customer_id   integer       NOT NULL REFERENCES dw.dim_customer ON DELETE CASCADE,
    name          varchar(255)  NOT NULL,
    revenue       numeric(14, 2) NOT NULL,
    min_revenue   numeric(14, 2) NOT NULL,
    PRIMARY KEY (snapshot_date, customer_id)
);

CREATE OR REPLACE PROCEDURE dw.sp_report_customer_revenue(
    min_revenue   numeric,
    snapshot_date date DEFAULT current_date
)
LANGUAGE plpgsql
AS $$
BEGIN
    DELETE FROM dw.report_customer_revenue AS r
    WHERE r.snapshot_date = sp_report_customer_revenue.snapshot_date;

    INSERT INTO dw.report_customer_revenue
    SELECT sp_report_customer_revenue.snapshot_date, v.customer_id, v.name, v.revenue,
           sp_report_customer_revenue.min_revenue
    FROM dw.vw_customer_revenue AS v
    WHERE v.revenue > sp_report_customer_revenue.min_revenue;
END;
$$;

-- Sales by category for one customer. Looks the customer up by key and
-- fails if it does not exist, instead of checking the name against a
-- pattern (which rejected real customers and accepted any text that
-- merely contained "Cliente DSA <n>").
CREATE OR REPLACE FUNCTION dw.fn_customer_category_sales(
    p_customer_id integer,
    p_threshold   numeric DEFAULT 100000
)
RETURNS TABLE (category varchar, revenue numeric, above_threshold boolean)
LANGUAGE plpgsql
STABLE
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dw.dim_customer WHERE customer_id = p_customer_id) THEN
        RAISE EXCEPTION 'customer % does not exist', p_customer_id
            USING ERRCODE = 'no_data_found';
    END IF;

    RETURN QUERY
    SELECT p.category, sum(f.revenue), sum(f.revenue) > p_threshold
    FROM dw.fact_sales AS f
    JOIN dw.dim_product AS p USING (product_id)
    WHERE f.customer_id = p_customer_id
    GROUP BY p.category
    ORDER BY p.category;
END;
$$;

-- Audit of the customer dimension. Old and new rows go in as jsonb, so
-- adding a column to dim_customer does not require changing the trigger.
-- An UPDATE that changes nothing is not logged.
CREATE TABLE IF NOT EXISTS dw.audit_customer (
    audit_id    bigserial PRIMARY KEY,
    operation   char(1)     NOT NULL CHECK (operation IN ('I', 'U', 'D')),
    customer_id integer     NOT NULL,
    old_row     jsonb,
    new_row     jsonb,
    changed_by  text        NOT NULL DEFAULT current_user,
    changed_at  timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE OR REPLACE FUNCTION dw.fn_audit_customer()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO dw.audit_customer (operation, customer_id, old_row, new_row)
    VALUES (
        left(TG_OP, 1),
        coalesce(NEW.customer_id, OLD.customer_id),
        CASE WHEN TG_OP <> 'INSERT' THEN to_jsonb(OLD) END,
        CASE WHEN TG_OP <> 'DELETE' THEN to_jsonb(NEW) END
    );
    RETURN NULL;  -- ignored in AFTER triggers
END;
$$;

DROP TRIGGER IF EXISTS trg_audit_customer_ins_del ON dw.dim_customer;
CREATE TRIGGER trg_audit_customer_ins_del
AFTER INSERT OR DELETE ON dw.dim_customer
FOR EACH ROW EXECUTE FUNCTION dw.fn_audit_customer();

DROP TRIGGER IF EXISTS trg_audit_customer_upd ON dw.dim_customer;
CREATE TRIGGER trg_audit_customer_upd
AFTER UPDATE ON dw.dim_customer
FOR EACH ROW
WHEN (OLD.* IS DISTINCT FROM NEW.*)
EXECUTE FUNCTION dw.fn_audit_customer();
