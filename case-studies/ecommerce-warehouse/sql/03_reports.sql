-- Report queries. Each one starts with "-- name:" so warehouse.py can load it.
-- Parameters use psycopg's %(name)s style.

-- name: products_over_price
-- The course writes (category = 'Categoria 2' AND price > 350) OR price > 350,
-- which is the same set as price > 350.
SELECT name, list_price, category
FROM dw.dim_product
WHERE list_price > %(min_price)s
ORDER BY list_price DESC;

-- name: price_by_category
SELECT category,
       count(*)                  AS products,
       round(avg(list_price), 2) AS avg_price,
       min(list_price)           AS min_price,
       max(list_price)           AS max_price
FROM dw.dim_product
GROUP BY category
ORDER BY category;

-- name: revenue_by_city
SELECT c.country, c.city,
       count(DISTINCT c.customer_id) AS customers,
       count(*)                      AS order_lines,
       sum(f.revenue)                AS revenue
FROM dw.fact_sales AS f
JOIN dw.dim_customer AS c USING (customer_id)
GROUP BY c.country, c.city
ORDER BY revenue DESC;

-- name: weekday_revenue
-- Weekend filter from the date dimension, not from a padded weekday name.
SELECT d.iso_weekday, d.weekday_name,
       count(*)                 AS order_lines,
       round(avg(f.revenue), 2) AS avg_revenue,
       round(stddev(f.revenue) / sqrt(count(*))::numeric, 2) AS std_error
FROM dw.fact_sales AS f
JOIN dw.dim_date AS d USING (date_key)
WHERE NOT d.is_weekend
GROUP BY d.iso_weekday, d.weekday_name
ORDER BY d.iso_weekday;

-- name: freight_by_country_category
SELECT c.country, p.category,
       sum(f.quantity)     AS units,
       sum(f.freight_cost) AS freight_cost
FROM dw.fact_sales AS f
JOIN dw.dim_customer AS c USING (customer_id)
JOIN dw.dim_product  AS p USING (product_id)
JOIN dw.dim_date     AS d USING (date_key)
WHERE d.year = %(year)s
GROUP BY c.country, p.category
ORDER BY c.country, p.category;

-- name: customers_above_average
-- Grouped by key, not by name: two customers can share a name.
WITH per_customer AS (
    SELECT customer_id, sum(revenue) AS revenue
    FROM dw.fact_sales
    GROUP BY customer_id
),
ranked AS (
    SELECT customer_id, revenue, avg(revenue) OVER () AS avg_revenue
    FROM per_customer
)
SELECT c.customer_id, c.name, r.revenue,
       round(r.revenue / r.avg_revenue - 1, 4) AS above_average_pct
FROM ranked AS r
JOIN dw.dim_customer AS c USING (customer_id)
WHERE r.revenue > r.avg_revenue
ORDER BY r.revenue DESC;

-- name: running_revenue
-- ROWS frame and sale_id as tiebreaker: with the default RANGE frame,
-- two sales on the same day get the same running total.
SELECT c.name, d.full_date, f.sale_id, f.revenue,
       sum(f.revenue) OVER (
           PARTITION BY f.customer_id
           ORDER BY d.full_date, f.sale_id
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
       ) AS running_revenue
FROM dw.fact_sales AS f
JOIN dw.dim_customer AS c USING (customer_id)
JOIN dw.dim_date     AS d USING (date_key)
WHERE f.customer_id = %(customer_id)s
ORDER BY d.full_date, f.sale_id;
