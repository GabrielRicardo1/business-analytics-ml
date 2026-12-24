# Seasonal demand and stock with SQL and an LLM

**English** · [Português](README.pt-BR.md)

Project 7 of the course. A store wants to forecast demand for its seasonal products and adjust stock. The course builds a PostgreSQL database in Docker with ten tables (products, sales, stock, seasons, forecast, restocking, purchase orders), joins everything per product in one SQL query and sends each row to Llama 3 through Ollama, asking for an assessment. The ten answers are saved to a CSV that ships with the course material.

Here the database is the same, in DuckDB, with the same tables and foreign keys. I did not run a language model: I checked the answers the course saved and wrote the notes from numbers computed in SQL, with a writer that can be swapped for a local LLM.

[Notebook](seasonal_demand.ipynb) (in Portuguese)

## What came out

- The course model gets one sentence per product with no dates at all, and units sold formatted as `$3.00`. Without dates there is no sales rate, no stock cover and no seasonality to work out. The category filter leaves out two of the four seasonal products (rice at Christmas, teddy bear at back-to-school). In the query the side tables go into the GROUP BY: a second restock row duplicates the product, and a season entered twice doubles its sales.
- The ten answers: three say buy more, five say stock is fine and two say cut to numbers with no basis. Nine treat units as money. Six talk about history or precision the model could not have known; the one for running shoes builds a January to December sales table. Seven of the ten contain numbers that were not in the prompt. None notices that stock is far too high.
- The data is 50 sales over 51 days (2024-01-15 to 2024-03-05) in a fixed rotation: sale k is product ((k - 1) mod 20) + 1. Only back-to-school falls inside that window, with 3 units in it and 3 outside. There is no series to estimate seasonality from.
- The forecast is a copy of the stock for all 15 products that have one; restock and purchase order repeat the same number (only the leather jacket has 80 against 81). Stock is not reduced by sales after the restock date. Only 7 of the 50 sales match price times quantity; 15 are above it, up to 30 times (3 kg of sugar for R$ 391.87).
- At the observed rate the shortest-lived stock is cooking oil, 250 days; the median is 768. Stock beyond 60 days of sales is worth R$ 207.6k of R$ 233.7k (89%, at sale price, since the database has no cost).
- For seasons still ahead I computed how much daily sales would have to rise during the date for the stockout probability to reach 5% (Poisson demand): 36 times for the smartphone on Mother's Day, 61 for socks on Father's Day, 6.7 for rice at Christmas.

![Stock cover by product](figures/cover.png)

The new notes use only numbers that come out of SQL, and a check matches every number and date in the text against the facts (rounding allowed). All 20 notes from the template writer pass; run on the course answers, the same check finds 14 invented numbers in the running shoes answer alone. `OllamaWriter` sends the same facts to a local Llama 3 and would go through the same check, but it was not run here.

For the business: nothing to restock across the 20 products, and the purchase the course model recommends for the smartphone, laptop and socks would add to stock that already lasts more than a year. The step before any model is fixing the data (forecast, net stock, sale values) and collecting at least two years of daily sales to estimate the effect of each date. The LLM is useful for writing from finished numbers, not for computing them.

## Files

| file | contents |
|---|---|
| [seasonal_demand.py](seasonal_demand.py) | DuckDB load, the course query and prompt, per-product facts, data checks, cover, season risk, excess stock |
| [insight_writer.py](insight_writer.py) | facts and model messages, `TemplateWriter`, `OllamaWriter`, number check, audit of the course answers |
| [sql/](sql) | course schema for DuckDB, the course query unchanged, the per-product query |
| [test_seasonal_demand.py](test_seasonal_demand.py), [test_insight_writer.py](test_insight_writer.py) | 18 tests, no network |
| [seasonal_demand.ipynb](seasonal_demand.ipynb) | the analysis |
| [data/](data) | the course CSVs unchanged, the Llama 3 answers saved by the course (`course_llm_output.csv`) and my reading of them (`course_output_review.csv`) |
| [output/notes.csv](output/notes.csv) | the 20 generated notes |

```
python -m pytest projects/07-seasonal-demand-llm
```
