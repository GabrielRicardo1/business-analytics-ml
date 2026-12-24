-- One row per product, all categories. Each side table is aggregated on its
-- own before the join, so extra rows in one of them cannot inflate another.
WITH sales_window AS (
    SELECT MIN(data_venda) AS first_sale,
           MAX(data_venda) AS last_sale,
           MAX(data_venda) - MIN(data_venda) + 1 AS window_days
    FROM projeto7.vendas
),
sales AS (
    SELECT id_produto,
           SUM(quantidade_vendida) AS units_sold,
           COUNT(*) AS sale_count,
           SUM(total_venda) AS revenue_recorded
    FROM projeto7.vendas
    GROUP BY id_produto
),
stock AS (
    SELECT id_produto,
           SUM(quantidade_em_estoque) AS stock_on_hand,
           MAX(data_ultimo_reabastecimento) AS last_restock
    FROM projeto7.estoque
    GROUP BY id_produto
),
sold_after_restock AS (
    SELECT s.id_produto, COALESCE(SUM(v.quantidade_vendida), 0) AS units
    FROM stock s
    LEFT JOIN projeto7.vendas v
           ON v.id_produto = s.id_produto AND v.data_venda > s.last_restock
    GROUP BY s.id_produto
),
latest_forecast AS (
    SELECT id_produto, data_forecast, quantidade_forecast
    FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY id_produto ORDER BY data_forecast DESC) AS rn
        FROM projeto7.forecast
    ) t
    WHERE rn = 1
),
next_season AS (
    SELECT id_produto, nome_temporada, data_inicio, data_fim
    FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY id_produto ORDER BY data_inicio) AS rn
        FROM projeto7.sazonalidade
    ) t
    WHERE rn = 1
),
restocked AS (
    SELECT id_produto, SUM(quantidade) AS units FROM projeto7.reabastecimento GROUP BY id_produto
),
ordered AS (
    SELECT id_produto, SUM(quantidade) AS units FROM projeto7.pedidos GROUP BY id_produto
)
SELECT
    p.id_produto AS product_id,
    p.nome_produto AS product,
    c.nome_categoria AS category,
    f.nome_fornecedor AS supplier,
    p.preco_unitario AS unit_price,
    COALESCE(sa.units_sold, 0) AS units_sold,
    COALESCE(sa.sale_count, 0) AS sale_count,
    sa.revenue_recorded,
    w.first_sale,
    w.last_sale,
    w.window_days,
    st.stock_on_hand,
    st.last_restock,
    COALESCE(sar.units, 0) AS sold_after_restock,
    lf.data_forecast AS forecast_date,
    lf.quantidade_forecast AS forecast_units,
    rs.units AS restocked_units,
    od.units AS ordered_units,
    ns.nome_temporada AS season,
    ns.data_inicio AS season_start,
    ns.data_fim AS season_end
FROM projeto7.produtos p
JOIN projeto7.categorias c ON c.id_categoria = p.id_categoria
JOIN projeto7.fornecedores f ON f.id_fornecedor = p.id_fornecedor
CROSS JOIN sales_window w
LEFT JOIN sales sa ON sa.id_produto = p.id_produto
LEFT JOIN stock st ON st.id_produto = p.id_produto
LEFT JOIN sold_after_restock sar ON sar.id_produto = p.id_produto
LEFT JOIN latest_forecast lf ON lf.id_produto = p.id_produto
LEFT JOIN next_season ns ON ns.id_produto = p.id_produto
LEFT JOIN restocked rs ON rs.id_produto = p.id_produto
LEFT JOIN ordered od ON od.id_produto = p.id_produto
ORDER BY p.id_produto;
