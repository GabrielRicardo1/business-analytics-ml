# Business analytics and machine learning

**English** · [Português](README.pt-BR.md)

Projects from the course Business Analytics and Machine Learning for Data Science Projects, one of the six courses in the Data Science Academy's Data Scientist 4.0 program.

Each project starts from a business question. Models are compared against the simplest reasonable baseline and evaluated the way they would actually be used. Notebook text and charts are in Portuguese; code, file names and comments are in English.

## Projects

| # | project | techniques | outcome |
|---|---|---|---|
| 01 | [RFM segmentation](projects/01-rfm-segmentation) ([dashboard](https://gabrielricardo1.github.io/business-analytics-ml/projects/01-rfm-segmentation/dashboard/)) | RFM at the order level, rule-based segments, six-month repurchase backtest, static dashboard in PT-BR and EN | The course's VIP segment is always empty (operator precedence) and its frequency counts file rows; only repeat buyers predict repurchase (6.4% against 1.2%) |
| 03 | [Machine learning process template](projects/03-ml-process-template) | split by recording, amplitude features, logistic regression, Gaussian Naive Bayes, XGBoost, grouped cross-validation, recording-level bootstrap, false alarms per hour | The course's "IoT sensor" data is the UCI epileptic seizure EEG set; logistic regression goes from a validation AUC of 0.51 to 0.994 with six amplitude summaries (0.986 on the test set, against 0.990 for XGBoost), undersampling only shifts the threshold, and a 98% per-window specificity means 60 false alarms an hour unless the decision is made per recording |
| 04 | [Google and Microsoft building footprints in DuckDB](projects/04-open-buildings-duckdb) | DuckDB spatial on GeoParquet in S3, row-group pruning on bbox statistics, spatial joins, shape IoU and offset-direction test, per-cell precision thresholds | A Belo Horizonte box comes off S3 in 22 s reading 1.1% of Brazil's 18.5 GB; at least 14,000 of Lesotho's Microsoft footprints (9.5%) are copies of Google ones shifted about 6 m, which the merge rule lets through; 35% to 39% of Brazil's Google footprints clear their cell's 90% precision threshold |
| 06 | [A/B test on a geographic campaign](projects/06-geo-ab-test) | two-proportion z test, Newcombe interval, power and sample size, permutation chi-square, point-in-polygon with Natural Earth, spline logistic regression | A and B are a random split, not regions; by continent, latitude band or a smooth surface there is no sign that conversion varied with location (p 0.19 to 0.97), and the test only sees differences above 8.4 points |
| 07 | [Seasonal demand and stock with SQL and an LLM](projects/07-seasonal-demand-llm) | DuckDB with the course schema and foreign keys, per-product SQL facts, stock cover, Poisson stockout risk per season, data consistency checks, LLM writer behind an interface with a number check against the facts | The course sends Llama 3 one sentence per product with no dates and units formatted as dollars; of its ten answers three say buy more, nine read units as money and seven contain numbers not in the prompt. The forecast table is a copy of stock, and no product has less than 250 days of cover |
| 09 | [Support chatbot with recommendations](projects/09-support-chatbot) | FAQ retrieval with TF-IDF and multilingual embeddings (e5-small), evaluation set of rewordings and out-of-scope questions, cross-validated handoff threshold, related-question suggestions, Streamlit app without an LLM | The course's vector store selects nothing (2 chunks, top-2: every question gets the whole FAQ); its English embedding model finds the right pair for 52% to 67% of reworded questions against 87% to 90% for e5-small, and wrapping the question in the course prompt drops every retriever (e5 to 55%) |
| 12 | [Crypto news sentiment](projects/12-crypto-sentiment) | BERT fine-tuning in plain torch, 5-fold CV with Wilson and paired bootstrap intervals, zero-shot sentiment models, probe sentences, Streamlit app in PT-BR and EN | The course's English BERT (44%) cannot be told apart from always guessing one class; off-the-shelf Portuguese and multilingual sentiment models reach 70-73% with no training, and FinBERT-PT-BR fine-tuned on the course sentences reaches 78% (71% to 84%) |

![Six-month repurchase backtest, project 1](projects/01-rfm-segmentation/figures/backtest.png)

![Recall against false alarms per hour, project 3](projects/03-ml-process-template/figures/recall-vs-false-alarms.png)

![Microsoft footprints that are shifted copies of Google ones, project 4](projects/04-open-buildings-duckdb/figures/shifted-copies.png)

## Case studies

| # | case study | techniques | outcome |
|---|---|---|---|
| 1 and 2 | [E-commerce data warehouse](case-studies/ecommerce-warehouse) | PostgreSQL star schema, set-based synthetic load, window functions, views and materialized views, procedure, function, jsonb audit trigger, query plans | The course's generator never assigns customers to one of the six cities and computes revenue without the product price; its materialized view is empty in 14% of runs, and its indexes do not enter the plan of the query they were meant to speed up |

## Running it

```
python -m venv .venv
.venv\Scripts\activate           # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
node --test projects/01-rfm-segmentation/dashboard/i18n.test.mjs
jupyter lab
```

To reproduce the notebooks with the same package versions they were run with, install with `pip install -r requirements.txt -c constraints.txt`; the CI keeps using the latest versions.

The warehouse tests need a PostgreSQL reachable through `WAREHOUSE_DSN` and are skipped without one; CI runs them against a Postgres service container.

Projects 9 and 12 have their own `requirements.txt` for the app and notebook (Streamlit, sentence-transformers or transformers, which pull in torch); their tests run without them, and the ones that need the model are skipped.
