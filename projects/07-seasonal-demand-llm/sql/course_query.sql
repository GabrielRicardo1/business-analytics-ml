-- The query in Projeto7-04-LLM.py, unchanged. Every side table is joined to
-- the sales rows before the GROUP BY, so a product with two rows in estoque,
-- sazonalidade, forecast or reabastecimento gets its sales counted twice.
SELECT
    p.id_produto AS id_produto,
    p.nome_produto AS nome_produto,
    c.nome_categoria AS nome_categoria,
    f.nome_fornecedor AS nome_fornecedor,
    COALESCE(SUM(v.quantidade_vendida), 0) AS total_vendido,
    COALESCE(e.quantidade_em_estoque, 0) AS quantidade_em_estoque,
    COALESCE(s.nome_temporada, 'Nenhuma') AS temporada,
    COALESCE(fore.quantidade_forecast, 0) AS quantidade_forecast,
    COALESCE(re.quantidade, 0) AS quantidade_reabastecida
FROM
    projeto7.produtos p
LEFT JOIN
    projeto7.categorias c ON p.id_categoria = c.id_categoria
LEFT JOIN
    projeto7.fornecedores f ON p.id_fornecedor = f.id_fornecedor
LEFT JOIN
    projeto7.vendas v ON p.id_produto = v.id_produto
LEFT JOIN
    projeto7.estoque e ON p.id_produto = e.id_produto
LEFT JOIN
    projeto7.sazonalidade s ON p.id_produto = s.id_produto
LEFT JOIN
    projeto7.forecast fore ON p.id_produto = fore.id_produto
LEFT JOIN
    projeto7.reabastecimento re ON p.id_produto = re.id_produto
WHERE
    c.nome_categoria IN ('Eletrônicos', 'Roupas')
GROUP BY
    p.id_produto, p.nome_produto, c.nome_categoria, f.nome_fornecedor,
    e.quantidade_em_estoque, e.data_ultimo_reabastecimento,
    s.nome_temporada, s.data_inicio, s.data_fim,
    fore.quantidade_forecast, re.quantidade, re.data_reabastecimento
ORDER BY
    p.id_produto;
