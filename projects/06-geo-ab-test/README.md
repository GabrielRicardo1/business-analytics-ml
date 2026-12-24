# A/B test on a geographic campaign

**English** · [Português](README.pt-BR.md)

Project 6 of the course. A company ran a digital marketing campaign across several geographic areas and wants to know whether the conversion rate depended on where the targeted users were. The brief asks for a choice, with reasons, between a parametric and a non-parametric test.

The data has 1,000 users with a group (A or B), latitude, longitude and a 0/1 conversion flag. The course notebook compares A with B, runs Shapiro-Wilk and Levene to check the t test assumptions, switches to Mann-Whitney because normality fails, gets p = 0.59 and concludes that location has no effect on conversion.

[Notebook](geo_ab_test.ipynb) (in Portuguese)

## What came out

- A and B are not regions. Both groups are spread over the whole map with the same latitude and longitude distributions (Kolmogorov-Smirnov, p = 0.47 and 0.35): they are a random split, as in an ordinary A/B test of two ad versions. B converted 31.6% and A 30.0%, a difference of 1.6 points with a 95% interval from -4.2 to +7.3 points.
- To answer the location question I matched each point against the Natural Earth country outlines. 670 of the 1,000 users are at sea and 94 are in Antarctica; latitude and longitude are uniform over the map rectangle, which puts 34.6% of the points above 60° where only 13.4% of the Earth's surface is. The coordinates are random draws, so the exercise is about method.
- By continent (with the ocean as one more region), by 30° latitude band, or with a logistic regression on latitude and longitude splines, there is no evidence of a difference: permutation p of 0.19, 0.97 and LR test p of 0.56. Oceania (60%, 10 users) and Europe (20%, 64 users) stand out on the chart, but a deviation that large shows up in 32% of the shuffles when one looks for the most extreme of eight groups.
- On the test choice: conversion is a Bernoulli variable, so the comparison is between two proportions, and the two-proportion z test (the 2x2 chi-square) is the test, with Fisher's exact test as a check (p = 0.63). Shapiro-Wilk rejects any 0/1 sample. scipy's Levene centres on the median, which is 0 here, so it returns exactly the t test p-value (0.591619). Mann-Whitney on 0/1 gives the chi-square p. Parametric or not, the answer is the same.
- With 490 and 510 users the A/B comparison has 80% power only for differences of 8.4 points or more; a continent of median size (48 users) against the rest needs 19 points. Detecting 5 points would take 1,377 users per group.

![Conversion by continent](figures/continents.png)

For the business: no sign that conversion varied with location, but the sample only sees large differences, and the location data does not look like real customers. Before any geographic targeting decision, check how location is recorded and set the regions and sample size before the next campaign.

## Files

| file | contents |
|---|---|
| [geo_ab.py](geo_ab.py) | loading, point-in-country lookup, two-proportion test, power, permutation tests, the course's tests |
| [test_geo_ab.py](test_geo_ab.py) | 14 tests |
| [geo_ab_test.ipynb](geo_ab_test.ipynb) | the analysis |
| [data/campaign.csv](data/campaign.csv) | the course dataset, unchanged |
| [data/countries_110m.geojson](data/countries_110m.geojson) | Natural Earth 1:110m countries, name and continent only, coordinates rounded to 3 decimals |

```
python -m pytest projects/06-geo-ab-test
```

Country outlines: [Natural Earth](https://www.naturalearthdata.com/), public domain.
