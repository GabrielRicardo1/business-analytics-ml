# Segmentação RFM dos clientes da Olist

[English](README.md) · **Português**

Projeto 1 do curso. O pedido: segmentar os clientes por recência, frequência e valor (RFM) e montar um dashboard interativo para a área de marketing, com o [dataset público da Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) na versão preparada pela Data Science Academy (pedidos de setembro de 2016 a setembro de 2018).

Refiz a conta no nível do pedido, comparei com a do curso e depois testei se os segmentos dizem algo sobre quem volta a comprar.

[Dashboard](https://gabrielricardo1.github.io/business-analytics-ml/projects/01-rfm-segmentation/dashboard/) · [Notebook](rfm_segmentation.ipynb)

## O que saiu

- O arquivo do curso tem uma linha por pedido, item, pagamento e avaliação, e um pedido chega a ocupar 63 linhas. Contando linhas, o curso coloca 14.172 clientes no grupo de "compra mais de uma vez". Só 2.849 fizeram mais de um pedido, e 2.023 compraram em mais de um dia. Somar `payment_value` nas linhas infla a receita em 28,9%.
- O segmento VIP do curso sai sempre vazio. A condição `Segmento_RFM >= 424 | (Score_RFM >= 9)` é lida como `Segmento_RFM >= (424 | (Score_RFM >= 9))`, porque `|` tem precedência maior que `>=`, e nenhum cliente alcança o valor. Com os parênteses no lugar seriam 9.003 VIPs. O treemap estático do curso junta rótulos escritos à mão com tamanhos em ordem alfabética, então os seis blocos saem com o nome errado e o maior deles (45.421 clientes) aparece como VIP.
- 97,8% dos clientes compraram num único dia. A frequência vira sim ou não, e a recência fica em faixas de dias (90, 180, 365) tiradas do intervalo entre compras: metade de quem voltou voltou em até 69 dias.
- A recompra tem duas definições no portfólio, e as duas estão certas. Por pedidos, 2.849 clientes (cerca de 3%) compraram mais de uma vez, a definição por trás dos "3% dos clientes compraram mais de uma vez" do [projeto de storytelling da Olist](https://github.com/GabrielRicardo1/olist-storytelling). Por dias de compra, que é o que os segmentos e o dashboard usam, 2.023 clientes (2,2%) voltaram, porque vários pedidos no mesmo dia contam como uma compra.
- Para testar os segmentos, montei-os com os dados até 1/3/2018 e olhei os seis meses seguintes. 1,18% da base comprou de novo. Os recorrentes ativos voltaram 6,4%, 5,4 vezes a média, e ficaram entre 6,2% e 7,2% em três datas de corte diferentes. Quem gastou muito numa compra só voltou 0,9%, abaixo da média. A recência sozinha chega a AUC de 0,57 e a soma R + F + M a 0,56, e os recorrentes são só 7% de quem voltou.

![Taxa de recompra por segmento](figures/backtest.png)

Os segmentos descrevem onde está a receita que já entrou. Para decidir com quem falar, ajudam num grupo, o dos recorrentes, e no momento: a comunicação pós-compra precisa cair nos dois ou três primeiros meses.

## Arquivos

| arquivo | conteúdo |
|---|---|
| [rfm.py](rfm.py) | tabela de pedidos, RFM, regras dos segmentos, backtest, dados do dashboard |
| [rfm_course.py](rfm_course.py) | o notebook do curso reproduzido, condição do VIP incluída |
| [test_rfm_segmentation.py](test_rfm_segmentation.py) | 25 testes |
| [rfm_segmentation.ipynb](rfm_segmentation.ipynb) | a análise |
| [data/orders.csv.gz](data/orders.csv.gz) | uma linha por pedido (97.255), com o hash do cliente trocado por um número |
| [dashboard/](dashboard/) | página estática, PT-BR e EN, 13 testes com `node --test` |

O extrato sai do CSV do curso com `python rfm.py dataset.csv`. Depois de mudar os segmentos, `python rfm.py --dashboard` reescreve `dashboard/data.js`; um teste falha se ele estiver desatualizado.

```
python -m pytest projects/01-rfm-segmentation
node --test projects/01-rfm-segmentation/dashboard/i18n.test.mjs
```

Dados: Olist, CC BY-NC-SA 4.0.
