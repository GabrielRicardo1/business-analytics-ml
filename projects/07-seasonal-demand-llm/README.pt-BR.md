# Demanda sazonal e estoque com SQL e LLM

[English](README.md) · **Português**

Projeto 7 do curso. Uma loja quer prever a demanda dos produtos sazonais e ajustar o estoque. O curso monta um banco PostgreSQL em Docker com dez tabelas (produtos, vendas, estoque, temporadas, previsão, reabastecimento, pedidos), junta tudo por produto numa consulta SQL e manda cada linha para o Llama 3, pelo Ollama, pedindo um parecer. As dez respostas ficam num CSV, que vem junto com o material.

Aqui o banco é o mesmo, em DuckDB, com as mesmas tabelas e chaves estrangeiras. Não rodei modelo de linguagem: conferi as respostas que o curso salvou e escrevi as notas a partir de números calculados em SQL, com um gerador que pode ser trocado por um LLM local.

[Notebook](seasonal_demand.ipynb)

## O que saiu

- O modelo do curso recebe uma frase por produto sem nenhuma data, com a quantidade vendida formatada como `$3.00`. Sem datas não dá para calcular ritmo de venda, cobertura nem sazonalidade. O filtro de categoria deixa de fora dois dos quatro produtos sazonais (Arroz no Natal e Ursinho de Pelúcia na Volta às Aulas). Na consulta, as tabelas laterais entram no GROUP BY: um segundo reabastecimento duplica o produto, e uma temporada cadastrada duas vezes dobra as vendas.
- As dez respostas: três mandam comprar mais, cinco dizem que o estoque está adequado e duas mandam reduzir para números sem base. Nove tratam unidades como dinheiro. Seis falam de histórico ou de precisão que o modelo não tinha como saber; a do Tênis Esportivo monta uma tabela de vendas de janeiro a dezembro. Em 7 das 10 há números que não estavam no prompt. Nenhuma percebe que o estoque sobra.
- Os dados são 50 vendas em 51 dias (15/01 a 05/03/2024), num rodízio fixo: a venda k é do produto ((k - 1) mod 20) + 1. Só a Volta às Aulas cai dentro desse período, com 3 unidades nela e 3 fora. Não há série para estimar sazonalidade.
- A previsão é cópia do estoque nos 15 produtos que a têm; reabastecimento e pedido repetem o mesmo número (só a Jaqueta de Couro tem 80 contra 81). O estoque não desconta as vendas feitas depois do reabastecimento. Só 7 das 50 vendas batem com preço vezes quantidade; 15 saem acima, até 30 vezes (3 kg de açúcar por R$ 391,87).
- No ritmo observado, o estoque que menos dura é o do óleo de cozinha, 250 dias; a mediana é 768. Acima de 60 dias de venda há R$ 207,6 mil dos R$ 233,7 mil em estoque (89%, a preço de venda, porque o banco não tem custo).
- Para as temporadas à frente, calculei quanto a venda diária teria de subir durante a data para a chance de faltar produto chegar a 5% (demanda Poisson): 36 vezes para o Smartphone no Dia das Mães, 61 para as Meias no Dia dos Pais, 6,7 para o Arroz no Natal.

![Cobertura de estoque por produto](figures/cover.png)

As notas novas são escritas só com números que saem do SQL, e uma checagem compara cada número e data do texto com os fatos (aceitando arredondamento). As 20 notas do gerador por modelo de texto passam; aplicada às respostas do curso, a mesma checagem pega 14 números inventados só na do Tênis. O `OllamaWriter` manda os mesmos fatos para um Llama 3 local e passaria pela mesma checagem, mas não foi rodado aqui.

Para o negócio: nada a repor nos 20 produtos, e a compra que o modelo do curso recomenda para Smartphone, Laptop e Meias aumentaria um estoque que já dura mais de um ano. O passo antes de qualquer modelo é consertar a base (previsão, estoque líquido, valor das vendas) e juntar pelo menos dois anos de vendas diárias para estimar o efeito das datas. O LLM serve para redigir a partir de números prontos, não para calculá-los.

## Arquivos

| arquivo | conteúdo |
|---|---|
| [seasonal_demand.py](seasonal_demand.py) | carga no DuckDB, a consulta e o prompt do curso, fatos por produto, conferências, cobertura, risco nas temporadas, excesso |
| [insight_writer.py](insight_writer.py) | fatos e mensagens para o modelo, `TemplateWriter`, `OllamaWriter`, checagem de números, auditoria das respostas do curso |
| [sql/](sql) | esquema do curso em DuckDB, a consulta do curso sem alteração, a consulta por produto |
| [test_seasonal_demand.py](test_seasonal_demand.py), [test_insight_writer.py](test_insight_writer.py) | 18 testes, sem rede |
| [seasonal_demand.ipynb](seasonal_demand.ipynb) | a análise |
| [data/](data) | os CSVs do curso sem alteração, as respostas do Llama 3 salvas pelo curso (`course_llm_output.csv`) e a minha leitura delas (`course_output_review.csv`) |
| [output/notes.csv](output/notes.csv) | as 20 notas geradas |

```
python -m pytest projects/07-seasonal-demand-llm
```
