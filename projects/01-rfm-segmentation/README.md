# RFM segmentation of Olist customers

**English** · [Português](README.pt-BR.md)

Project 1 of the course. The brief: segment customers by recency, frequency and monetary value (RFM) and build an interactive dashboard for the marketing team, using the [Olist public dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) in the version prepared by Data Science Academy (orders from September 2016 to September 2018).

I redid the calculation at the order level, compared it with the course's, and then checked whether the segments say anything about who buys again.

[Dashboard](https://gabrielricardo1.github.io/business-analytics-ml/projects/01-rfm-segmentation/dashboard/) · [Notebook](rfm_segmentation.ipynb) (in Portuguese)

## What came out

- The course file has one row per order, item, payment and review, so one order can take up to 63 rows. Counting rows, the course puts 14,172 customers in the "buys more than once" group. Only 2,849 placed more than one order, and 2,023 bought on more than one day. Summing `payment_value` over the rows inflates revenue by 28.9%.
- The course's VIP segment is always empty. The condition `Segmento_RFM >= 424 | (Score_RFM >= 9)` is read as `Segmento_RFM >= (424 | (Score_RFM >= 9))`, because `|` binds tighter than `>=`, and no customer can reach it. With the parentheses fixed there would be 9,003 VIPs. The course's static treemap pairs hand-written labels with sizes sorted alphabetically, so all six blocks are mislabelled and the largest one (45,421 customers) shows up as VIP.
- 97.8% of the customers bought on a single day. Frequency becomes a yes/no flag, and recency is measured in day bands (90, 180, 365) taken from the gap between purchases: half of the customers who came back did so within 69 days.
- Repurchase has two definitions in the portfolio, and both are right. By orders, 2,849 customers (about 3%) bought more than once, the definition behind "3% of customers bought more than once" in the [Olist storytelling project](https://github.com/GabrielRicardo1/olist-storytelling). By purchase days, which is what the segments and the dashboard use, 2,023 customers (2.2%) came back, because several orders on the same day count as one purchase.
- To test the segments I built them with data up to 1 March 2018 and looked at the next six months. 1.18% of the base bought again. Active repeat buyers came back at 6.4%, 5.4 times the average, and stayed between 6.2% and 7.2% at three different cutoffs. High spenders with a single purchase came back at 0.9%, below average. Recency alone reaches an AUC of 0.57 and the summed RFM score 0.56, and the repeat buyers are only 7% of the customers who returned.

![Repurchase rate by segment](figures/backtest.png)

The segments describe where the revenue already is. For deciding who to contact they help with one group, the repeat buyers, and with timing: post-purchase messages have to land within the first two or three months.

## Files

| file | contents |
|---|---|
| [rfm.py](rfm.py) | order table, RFM, segment rules, backtest, dashboard data |
| [rfm_course.py](rfm_course.py) | the course notebook reproduced, VIP condition included |
| [test_rfm_segmentation.py](test_rfm_segmentation.py) | 25 tests |
| [rfm_segmentation.ipynb](rfm_segmentation.ipynb) | the analysis |
| [data/orders.csv.gz](data/orders.csv.gz) | one row per order (97,255), with the customer hash replaced by a number |
| [dashboard/](dashboard/) | static page, PT-BR and EN, 13 tests with `node --test` |

The extract comes from the course CSV with `python rfm.py dataset.csv`. After changing the segments, `python rfm.py --dashboard` rewrites `dashboard/data.js`; a test fails if it is out of date.

```
python -m pytest projects/01-rfm-segmentation
node --test projects/01-rfm-segmentation/dashboard/i18n.test.mjs
```

Data: Olist, CC BY-NC-SA 4.0.
