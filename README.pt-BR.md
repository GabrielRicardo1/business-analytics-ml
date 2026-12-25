# Business analytics e machine learning

[English](README.md) · **Português**

Projetos do curso Business Analytics e Machine Learning Para Projetos de Data Science, um dos seis da Formação Cientista de Dados 4.0 da Data Science Academy.

Cada projeto parte de uma pergunta de negócio. Os modelos são comparados com a referência mais simples que faça sentido e avaliados do jeito que seriam usados. O texto dos notebooks e os gráficos estão em português; código, nomes de arquivo e comentários, em inglês.

## Projetos

| # | projeto | o que saiu dele | técnicas |
|---|---|---|---|
| 01 | [Segmentação RFM](projects/01-rfm-segmentation) ([dashboard](https://gabrielricardo1.github.io/business-analytics-ml/projects/01-rfm-segmentation/dashboard/)) | Só quem já voltou indica recompra (6,4% contra 1,2% em seis meses). A frequência aqui conta pedidos, não linhas do arquivo, e o segmento VIP da aula sai sempre vazio por precedência de operador | RFM no nível do pedido, segmentos por regra, backtest de recompra em seis meses, dashboard estático em PT-BR e EN |
| 03 | [Template do processo de machine learning](projects/03-ml-process-template) | A regressão logística vai de AUC 0,51 a 0,994 na validação com seis resumos de amplitude (0,986 no teste, contra 0,990 do XGBoost); o undersampling só desloca o limiar, e especificidade de 98% por janela dá 60 alarmes falsos por hora se a decisão não for por gravação. Os dados que o curso chama de sensores IoT são a base de EEG de crises epilépticas da UCI | divisão por gravação, atributos de amplitude, regressão logística, Naive Bayes gaussiano, XGBoost, validação cruzada por grupo, bootstrap por gravação, alarmes falsos por hora |
| 04 | [Prédios do Google e da Microsoft no DuckDB](projects/04-open-buildings-duckdb) | Um retângulo de Belo Horizonte sai do S3 em 22 s lendo 1,1% dos 18,5 GB do Brasil; pelo menos 14 mil prédios da Microsoft no Lesoto (9,5%) são cópias de prédios do Google deslocadas uns 6 m, que a regra da fusão deixa passar; de 35% a 39% dos prédios do Google no Brasil passam no limiar de 90% de precisão da sua célula | DuckDB espacial sobre GeoParquet no S3, poda de row groups pelas estatísticas do bbox, joins espaciais, IoU de forma e teste de direção do deslocamento, limiares de precisão por célula |
| 06 | [Teste A/B em campanha geoespacial](projects/06-geo-ab-test) | A e B são uma divisão aleatória, não regiões; por continente, faixa de latitude ou superfície suave não há sinal de que a conversão variou com a localização (p de 0,19 a 0,97), e o teste só enxerga diferenças acima de 8,4 pontos | teste z de duas proporções, intervalo de Newcombe, poder e tamanho de amostra, qui-quadrado por permutação, ponto em polígono com Natural Earth, regressão logística com splines |
| 07 | [Demanda sazonal e estoque com SQL e LLM](projects/07-seasonal-demand-llm) | Nenhum produto tem menos de 250 dias de cobertura de estoque, e a tabela de previsão é cópia do estoque. Das dez respostas do Llama 3 que vêm no material, três mandam comprar mais, nove leem unidade como dinheiro e sete têm números que não estavam no prompt, que levava uma frase por produto sem datas e com unidades formatadas como dólar | DuckDB com o esquema original e as chaves estrangeiras, fatos por produto em SQL, cobertura de estoque, risco de ruptura por temporada com Poisson, conferência dos dados, redator de LLM atrás de uma interface com checagem dos números contra os fatos |
| 09 | [Chatbot de suporte com recomendação](projects/09-support-chatbot) | O e5-small acha o par certo do FAQ em 87% a 90% das reescritas, contra 52% a 67% do modelo de embeddings em inglês do app do curso, e embrulhar a pergunta no prompt do app derruba todas as buscas (e5 para 55%). Do jeito que vem, o banco vetorial não escolhe nada (2 pedaços, top-2): toda pergunta recebe o FAQ inteiro | busca no FAQ com TF-IDF e embeddings multilíngues (e5-small), conjunto de avaliação com reescritas e perguntas fora do FAQ, limiar de encaminhamento em validação cruzada, sugestão de perguntas relacionadas, app Streamlit sem LLM |
| 12 | [Sentimento de notícias sobre cripto](projects/12-crypto-sentiment) | Modelos de sentimento prontos em português e multilíngue chegam a 70-73% sem treino, e o FinBERT-PT-BR afinado nas frases do curso chega a 78% (71% a 84%). O BERT inglês original (44%) não se distingue de chutar sempre uma classe | fine-tuning de BERT em torch puro, CV de 5 folds com intervalos de Wilson e bootstrap pareado, modelos de sentimento sem treino, frases de sonda, app Streamlit em PT-BR e EN |

![Backtest de recompra em seis meses, projeto 1](projects/01-rfm-segmentation/figures/backtest.png)

![Recall contra alarmes falsos por hora, projeto 3](projects/03-ml-process-template/figures/recall-vs-false-alarms.png)

![Prédios da Microsoft que são cópias deslocadas dos do Google, projeto 4](projects/04-open-buildings-duckdb/figures/shifted-copies.png)

## Estudos de caso

| # | estudo de caso | o que saiu dele | técnicas |
|---|---|---|---|
| 1 e 2 | [Data warehouse de e-commerce](case-studies/ecommerce-warehouse) | Com 1 milhão de vendas, os índices do script de otimização não entram no plano da consulta que deveriam acelerar, e a view materializada responde a ela sem tocar na tabela fato. A view original sai vazia em 14% das execuções do gerador de dados, que nunca põe cliente numa das seis cidades e calcula o faturamento sem o preço do produto | modelo estrela no PostgreSQL, carga sintética em lote, funções de janela, views e view materializada, procedure, função, auditoria em jsonb, planos de execução |

## Notas sobre o material

Alguns arquivos do curso não são o que o material diz: os dados de "sensores IoT" do projeto 3 são uma base pública de EEG, e o arquivo do projeto 1 tem uma linha por pedido, item, pagamento e avaliação, o que infla a frequência e a receita quando se contam linhas. O README de cada projeto explica onde a versão dele se afasta do notebook do curso.

## Como rodar

```
python -m venv .venv
.venv\Scripts\activate           # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
node --test projects/01-rfm-segmentation/dashboard/i18n.test.mjs
jupyter lab
```

Para reproduzir os notebooks com as mesmas versões dos pacotes com que rodaram, instale com `pip install -r requirements.txt -c constraints.txt`; o CI continua usando as versões mais recentes.

Os testes do warehouse precisam de um PostgreSQL acessível por `WAREHOUSE_DSN` e são pulados sem ele; no CI eles rodam contra um Postgres de serviço.

Os projetos 9 e 12 têm um `requirements.txt` próprio para o app e o notebook (Streamlit, sentence-transformers ou transformers, que trazem o torch); os testes rodam sem isso, e os que precisam do modelo são pulados.
