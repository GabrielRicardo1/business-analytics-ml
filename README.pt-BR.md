# Business analytics e machine learning

[English](README.md) · **Português**

Projetos do curso Business Analytics e Machine Learning Para Projetos de Data Science, um dos seis da Formação Cientista de Dados 4.0 da Data Science Academy.

Cada projeto parte de uma pergunta de negócio. Os modelos são comparados com a referência mais simples que faça sentido e avaliados do jeito que seriam usados. O texto dos notebooks e os gráficos estão em português; código, nomes de arquivo e comentários, em inglês.

## Projetos

| # | projeto | técnicas | o que saiu dele |
|---|---|---|---|
| 01 | [Segmentação RFM](projects/01-rfm-segmentation) ([dashboard](https://gabrielricardo1.github.io/business-analytics-ml/projects/01-rfm-segmentation/dashboard/)) | RFM no nível do pedido, segmentos por regra, backtest de recompra em seis meses, dashboard estático em PT-BR e EN | O segmento VIP do curso sai sempre vazio (precedência de operador) e a frequência conta linhas do arquivo; só quem já voltou indica recompra (6,4% contra 1,2%) |
| 03 | [Template do processo de machine learning](projects/03-ml-process-template) | divisão por gravação, atributos de amplitude, regressão logística, Naive Bayes gaussiano, XGBoost, validação cruzada por grupo, bootstrap por gravação, alarmes falsos por hora | Os "sensores IoT" do curso são a base de EEG de crises epilépticas da UCI; a regressão logística vai de AUC 0,51 a 0,994 na validação com seis resumos de amplitude (0,986 no teste, contra 0,990 do XGBoost), o undersampling só desloca o limiar, e especificidade de 98% por janela dá 60 alarmes falsos por hora se a decisão não for por gravação |
| 04 | [Prédios do Google e da Microsoft no DuckDB](projects/04-open-buildings-duckdb) | DuckDB espacial sobre GeoParquet no S3, poda de row groups pelas estatísticas do bbox, joins espaciais, IoU de forma e teste de direção do deslocamento, limiares de precisão por célula | Um retângulo de Belo Horizonte sai do S3 em 22 s lendo 1,1% dos 18,5 GB do Brasil; pelo menos 14 mil prédios da Microsoft no Lesoto (9,5%) são cópias de prédios do Google deslocadas uns 6 m, que a regra da fusão deixa passar; de 35% a 39% dos prédios do Google no Brasil passam no limiar de 90% de precisão da sua célula |
| 06 | [Teste A/B em campanha geoespacial](projects/06-geo-ab-test) | teste z de duas proporções, intervalo de Newcombe, poder e tamanho de amostra, qui-quadrado por permutação, ponto em polígono com Natural Earth, regressão logística com splines | A e B são uma divisão aleatória, não regiões; por continente, faixa de latitude ou superfície suave não há sinal de que a conversão variou com a localização (p de 0,19 a 0,97), e o teste só enxerga diferenças acima de 8,4 pontos |
| 07 | [Demanda sazonal e estoque com SQL e LLM](projects/07-seasonal-demand-llm) | DuckDB com o esquema e as chaves estrangeiras do curso, fatos por produto em SQL, cobertura de estoque, risco de ruptura por temporada com Poisson, conferência dos dados, redator de LLM atrás de uma interface com checagem dos números contra os fatos | O curso manda ao Llama 3 uma frase por produto sem datas e com unidades formatadas como dólar; das dez respostas, três mandam comprar mais, nove leem unidade como dinheiro e sete têm números que não estavam no prompt. A previsão é cópia do estoque, e nenhum produto tem menos de 250 dias de cobertura |
| 09 | [Chatbot de suporte com recomendação](projects/09-support-chatbot) | busca no FAQ com TF-IDF e embeddings multilíngues (e5-small), conjunto de avaliação com reescritas e perguntas fora do FAQ, limiar de encaminhamento em validação cruzada, sugestão de perguntas relacionadas, app Streamlit sem LLM | O banco vetorial do curso não escolhe nada (2 pedaços, top-2: toda pergunta recebe o FAQ inteiro); o modelo de embeddings em inglês acha o par certo em 52% a 67% das reescritas, contra 87% a 90% do e5-small, e embrulhar a pergunta no prompt do curso derruba todas as buscas (e5 para 55%) |
| 12 | [Sentimento de notícias sobre cripto](projects/12-crypto-sentiment) | fine-tuning de BERT em torch puro, CV de 5 folds com intervalos de Wilson e bootstrap pareado, modelos de sentimento sem treino, frases de sonda, app Streamlit em PT-BR e EN | O BERT inglês do curso (44%) não se distingue de chutar sempre uma classe; modelos de sentimento prontos em português e multilíngue chegam a 70-73% sem treino, e o FinBERT-PT-BR afinado nas frases do curso chega a 78% (71% a 84%) |

![Backtest de recompra em seis meses, projeto 1](projects/01-rfm-segmentation/figures/backtest.png)

![Recall contra alarmes falsos por hora, projeto 3](projects/03-ml-process-template/figures/recall-vs-false-alarms.png)

![Prédios da Microsoft que são cópias deslocadas dos do Google, projeto 4](projects/04-open-buildings-duckdb/figures/shifted-copies.png)

## Estudos de caso

| # | estudo de caso | técnicas | o que saiu dele |
|---|---|---|---|
| 1 e 2 | [Data warehouse de e-commerce](case-studies/ecommerce-warehouse) | modelo estrela no PostgreSQL, carga sintética em lote, funções de janela, views e view materializada, procedure, função, auditoria em jsonb, planos de execução | O gerador do curso nunca põe cliente numa das seis cidades e calcula o faturamento sem o preço do produto; a view materializada sai vazia em 14% das execuções, e os índices não entram no plano da consulta que deveriam acelerar |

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
