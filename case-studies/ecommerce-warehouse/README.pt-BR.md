# Data warehouse de e-commerce

[English](README.md) · **Português**

Estudos de caso 1 e 2 do curso: o modelo estrela de um portal de e-commerce no PostgreSQL, a carga das tabelas e os relatórios em SQL (consultas, views, view materializada, índices, procedure, função e trigger de auditoria). O curso sobe o banco num container Docker; aqui ele roda num PostgreSQL 17 local, e os testes rodam no CI contra um Postgres de serviço.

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
        int date_key PK "aaaammdd"
        smallint iso_weekday
        boolean is_weekend
    }
```

## O que mudou em relação ao material

Rodei os scripts originais num banco separado antes de mexer em qualquer coisa.

**Modelo e carga (estudo de caso 1)**

- A cidade do cliente é sorteada com `cidades[1 + trunc(random() * (6 - 1))]`, que nunca chega à sexta posição: Chicago não recebe nenhum cliente.
- O produto tem preço, mas a venda calcula o faturamento como `quantidade * random() * 100`. A correlação entre o preço do produto e o preço unitário cobrado foi de −0,007, e houve venda com faturamento 0,00. Aqui a fato guarda o preço cobrado (preço de tabela menos desconto) e um `CHECK` garante que faturamento é quantidade vezes preço.
- A fato não tinha chave primária, e as funções de carga só acrescentavam linhas: rodar de novo duplicava tudo. A carga daqui (`dw.load_synthetic`) substitui a anterior e dá os mesmos dados para a mesma semente.
- A carga das vendas sorteava cada chave com `ORDER BY random() LIMIT 1`, uma leitura inteira da dimensão por chave e por venda: 24 s para 10.000 vendas. Em uma consulta só, leva de 1 a 2 s.
- O dia da semana era gravado com `to_char(data, 'Day')`, que completa com espaços (`'Friday   '`). A dimensão de data agora tem chave `aaaammdd`, dia ISO e `is_weekend`.

![Preço do produto contra o preço cobrado](figures/price-vs-charged.png)

**Relatórios (estudo de caso 2)**

- `(categoria = 'Categoria 2' AND preço > 350) OR preço > 350` é o mesmo conjunto que `preço > 350`. O mesmo vale para a consulta com Nova York.
- O total acumulado com o quadro padrão da janela dá o mesmo valor a duas vendas do mesmo dia; aqui usa `ROWS` com o `sale_id` como desempate.
- A view materializada fixa o ano em 2024 e só guarda grupos acima de 30.000 de frete. No banco original ela saiu vazia; rodando uma réplica do gerador do curso mil vezes (`course_replica.py`), sai vazia em 14% das execuções e nunca mostra mais da metade dos grupos. A daqui guarda todos os anos e grupos, com índice único para `REFRESH ... CONCURRENTLY`.
- A procedure grava os clientes acima de 10.000 de faturamento, mas o menor cliente fatura centenas de milhares, então ela pega todos, e cada chamada acrescenta outra cópia. Aqui o corte é parâmetro e cada chamada substitui o retrato da data.
- A função valida o nome com `'Cliente DSA [0-9]+'`: recusa o "Bob Silva" que o script de auditoria insere e aceita `'xCliente DSA 7 qualquer coisa'`, devolvendo vazio. Aqui ela recebe a chave e falha se o cliente não existe.
- A trigger de auditoria registrava `UPDATE` que não muda nada e copiava as colunas uma a uma. Aqui grava a linha antiga e a nova em `jsonb`, só dispara quando algo muda e registra quem mudou.
- Com dados sem efeito de dia da semana, o ranking de dias úteis é sorteio: nas mil execuções da réplica cada dia fica em primeiro perto de 20% das vezes.

![Ranking de dia da semana](figures/weekday-noise.png)

**Índices**

O script de otimização cria índices nas chaves da fato para acelerar a consulta de frete por país e categoria. Com 1 milhão de vendas, o plano dessa consulta é o mesmo com e sem os índices (leitura sequencial da fato, que pega um quinto da tabela). O índice ajuda no extrato de um cliente, e a view materializada responde a consulta agregada sem tocar na fato.

| consulta (1 milhão de vendas) | linhas examinadas, sem / com índices | páginas lidas, sem / com índices |
|---|---|---|
| frete por país e categoria em 2024 | 1 milhão / 1 milhão | 10.405 / 10.405 |
| extrato de um cliente | 1 milhão / 19.888 | 10.477 / 8.874 |
| leitura da view materializada | 50 / 50 | 1 / 1 |

O extrato com índice ainda lê 85% das páginas porque as vendas de um cliente estão espalhadas pela tabela; os tempos estão no notebook, mas variam com a carga da máquina: a consulta de frete, com o mesmo plano, foi de 319 a 806 ms na mesma execução.

![Tempos com e sem índices](figures/index-timing.png)

## Arquivos

| arquivo | conteúdo |
|---|---|
| `sql/01_schema.sql` | esquema estrela |
| `sql/02_load_synthetic.sql` | procedure de carga sintética |
| `sql/03_reports.sql` | relatórios, cada um com `-- name:` |
| `sql/04_objects.sql` | views, view materializada, procedure, função e auditoria |
| `warehouse.py` | monta o banco, roda relatórios e mede tempos |
| `course_replica.py` | gerador do curso reescrito em numpy |
| `ecommerce_warehouse.ipynb` | análise completa |
| `test_warehouse.py` | 12 testes contra o PostgreSQL |

## Como rodar

Precisa de um PostgreSQL acessível. A conexão vem de `WAREHOUSE_DSN` (padrão `host=localhost port=5437 dbname=warehouse user=postgres`); o notebook também usa um banco `warehouse_bench` para o teste com 1 milhão de linhas.

```
python -m pytest case-studies/ecommerce-warehouse
jupyter lab case-studies/ecommerce-warehouse/ecommerce_warehouse.ipynb
```

Sem banco, os testes são pulados.
