# Business analytics and machine learning

**English** · [Português](README.pt-BR.md)

Projects from the course Business Analytics and Machine Learning for Data Science Projects, one of the six courses in the Data Science Academy's Data Scientist 4.0 program.

Each project starts from a business question. Models are compared against the simplest reasonable baseline and evaluated the way they would actually be used. Notebook text and charts are in Portuguese; code, file names and comments are in English.

## Projects

| # | project | outcome | techniques |
|---|---|---|---|
| 01 | [RFM segmentation](projects/01-rfm-segmentation) ([dashboard](https://gabrielricardo1.github.io/business-analytics-ml/projects/01-rfm-segmentation/dashboard/)) | Only repeat buyers predict repurchase (6.4% against 1.2% over six months). Frequency here counts orders, not file rows, and the VIP rule from the lessons is always empty because of operator precedence | RFM at the order level, rule-based segments, six-month repurchase backtest, static dashboard in PT-BR and EN |
| 03 | [Machine learning process template](projects/03-ml-process-template) | Logistic regression goes from a validation AUC of 0.51 to 0.994 with six amplitude summaries (0.986 on the test set, against 0.990 for XGBoost); undersampling only shifts the threshold, and a 98% per-window specificity means 60 false alarms an hour unless the decision is made per recording. The data the course calls IoT sensor readings is the UCI epileptic seizure EEG set | split by recording, amplitude features, logistic regression, Gaussian Naive Bayes, XGBoost, grouped cross-validation, recording-level bootstrap, false alarms per hour |
| 04 | [Google and Microsoft building footprints in DuckDB](projects/04-open-buildings-duckdb) | A Belo Horizonte box comes off S3 in 22 s reading 1.1% of Brazil's 18.5 GB; at least 14,000 of Lesotho's Microsoft footprints (9.5%) are copies of Google ones shifted about 6 m, which the merge rule lets through; 35% to 39% of Brazil's Google footprints clear their cell's 90% precision threshold | DuckDB spatial on GeoParquet in S3, row-group pruning on bbox statistics, spatial joins, shape IoU and offset-direction test, per-cell precision thresholds |
| 06 | [A/B test on a geographic campaign](projects/06-geo-ab-test) | A and B are a random split, not regions; by continent, latitude band or a smooth surface there is no sign that conversion varied with location (p 0.19 to 0.97), and the test only sees differences above 8.4 points | two-proportion z test, Newcombe interval, power and sample size, permutation chi-square, point-in-polygon with Natural Earth, spline logistic regression |
| 07 | [Seasonal demand and stock with SQL and an LLM](projects/07-seasonal-demand-llm) | No product has less than 250 days of stock cover, and the forecast table is a copy of stock. Of the ten Llama 3 answers shipped with the course, three say buy more, nine read units as money and seven contain numbers not in the prompt, which gave one sentence per product with no dates and units formatted as dollars | DuckDB with the original schema and foreign keys, per-product SQL facts, stock cover, Poisson stockout risk per season, data consistency checks, LLM writer behind an interface with a number check against the facts |
| 09 | [Support chatbot with recommendations](projects/09-support-chatbot) | e5-small finds the right FAQ pair for 87% to 90% of reworded questions, against 52% to 67% for the English embedding model in the course app, and wrapping the question in the app's prompt drops every retriever (e5 to 55%). As delivered, the vector store selects nothing (2 chunks, top-2), so every question gets the whole FAQ | FAQ retrieval with TF-IDF and multilingual embeddings (e5-small), evaluation set of rewordings and out-of-scope questions, cross-validated handoff threshold, related-question suggestions, Streamlit app without an LLM |
| 12 | [Crypto news sentiment](projects/12-crypto-sentiment) | Off-the-shelf Portuguese and multilingual sentiment models reach 70-73% with no training, and FinBERT-PT-BR fine-tuned on the course sentences reaches 78% (71% to 84%). The original English BERT (44%) cannot be told apart from always guessing one class | BERT fine-tuning in plain torch, 5-fold CV with Wilson and paired bootstrap intervals, zero-shot sentiment models, probe sentences, Streamlit app in PT-BR and EN |

![Six-month repurchase backtest, project 1](projects/01-rfm-segmentation/figures/backtest.png)

![Recall against false alarms per hour, project 3](projects/03-ml-process-template/figures/recall-vs-false-alarms.png)

![Microsoft footprints that are shifted copies of Google ones, project 4](projects/04-open-buildings-duckdb/figures/shifted-copies.png)

## Case studies

| # | case study | outcome | techniques |
|---|---|---|---|
| 1 and 2 | [E-commerce data warehouse](case-studies/ecommerce-warehouse) | With 1 million sales, the indexes from the optimization script do not enter the plan of the query they were meant to speed up, and the materialized view answers it without touching the fact table. The original view is empty in 14% of runs of the data generator, which never assigns customers to one of the six cities and computes revenue without the product price | PostgreSQL star schema, set-based synthetic load, window functions, views and materialized views, procedure, function, jsonb audit trigger, query plans |

## Notes on the course material

Some course files are not what the material says they are: the "IoT sensor" data in project 3 is a public EEG dataset, and the project 1 file has one row per order, item, payment and review, which inflates frequency and revenue when rows are counted. Each project README explains where its version departs from the course notebook.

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
