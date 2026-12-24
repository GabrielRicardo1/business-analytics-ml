# Google and Microsoft building footprints in DuckDB

**English** · [Português](README.pt-BR.md)

Project 4 of the course. The brief: analyse a very large geospatial dataset quickly, in SQL, with Python and DuckDB. The data is VIDA's merge of Google Open Buildings V3 and Microsoft Building Footprints, 2.5 billion footprints in GeoParquet on a public S3 bucket, one folder per country. The course notebook loads all of Brazil into memory (22 minutes, 141 million rows), counts buildings by source, and then compares the merged file with Google's original release inside a 3 × 2.3 km box in Maseru, Lesotho.

I reproduced the course's numbers, then looked at how much of the file each question needs, whether the merge is clean, and what the confidence column does to the counts.

[Notebook](open_buildings.ipynb) (in Portuguese)

## What came out

- Most questions don't need the 18.5 GB. The row count is in the Parquet metadata. The count by source only reads `bf_source`, 9.6 MB, and took 190 s, almost all of it HTTP requests to 146 files. The files are sorted by geohash, so a filter on the `bbox` columns lets DuckDB skip row groups: a box around Belo Horizonte touches 318 of 28,291 row groups (1.1%, 205 MB) and returned 1.4 million buildings in 22 s straight from S3.
- The course's counts come out the same (13,561 merged, 13,213 Google V3, 348 with no intersection), but the 348 are exactly the rows with `bf_source = 'microsoft'`: the spatial query rediscovers the source column. The 35-building gap between the two Google copies of Lesotho is 74 buildings out and 39 in, along the border, because the merge assigns a country by centroid with different boundaries.
- The merge drops a Microsoft footprint only when it intersects a Google one. Where the two imagery sources are misregistered by more than a house's width, the same roof traced by both models survives twice. Microsoft footprints within 1 m of a Google footprint have nearly the same shape as it (55% with shape IoU above 0.7, against 21% for Google-to-Google neighbours), and inside each ~5 km cell the offset points the same way (median mean-direction length 0.80, against 0.06 for Google pairs). Moving each cell's Microsoft footprints by the cell's vector, a median of 6 m, puts 18% of them on top of a Google footprint; moving them the other way, 0.3%. Estimating the vectors on half of the footprints and counting on the other half gives the same rate. In Lesotho that is at least 14,000 buildings counted twice, 9.5% of the Microsoft ones.
- Microsoft rows have no confidence at all, so `WHERE confidence >= x` silently deletes the whole source. Google publishes per-S2-cell confidence thresholds for 80/85/90% estimated precision and recommends starting at 90%. In the cell holding 91% of Lesotho's Google buildings the 90% threshold is 0.976 and no building reaches it. In Brazil, 35% to 39% of the 136 million Google buildings clear their cell's 90% threshold, and 75% to 78% clear 80%.

![Microsoft footprints moved by their cell's vector land on Google footprints](figures/shifted-copies.png)

For a national total these are small corrections or a matter of definition. At neighbourhood scale, which is where building counts get used (density, growth, exposure to floods or landslides), both of them change the answer, and both fixes are local: deduplication that allows for the cell's offset, and each cell's own confidence threshold instead of a fixed cut.

## Files

| file | contents |
|---|---|
| [open_buildings.py](open_buildings.py) | connection, bbox filter and row-group pruning, the course's AOI comparison, matching the two Google copies, shifted duplicates, precision thresholds, downloads |
| [test_open_buildings.py](test_open_buildings.py) | 27 tests, offline, on the extract and on synthetic footprints |
| [open_buildings.ipynb](open_buildings.ipynb) | the analysis |
| [data/maseru_merged.parquet](data/maseru_merged.parquet), [data/maseru_google_v3.parquet](data/maseru_google_v3.parquet) | footprints touching the course's box, from each release (13,561 and 13,213) |
| [data/score_thresholds_s2_level_4.csv](data/score_thresholds_s2_level_4.csv) | Google's precision thresholds per S2 cell |
| [data/brazil_row_groups.parquet](data/brazil_row_groups.parquet), [data/brazil_columns.csv](data/brazil_columns.csv) | Brazil's row-group statistics and bytes per column, from the Parquet metadata |
| [data/brazil_geohash4.parquet](data/brazil_geohash4.parquet) | Brazil's buildings by 4-letter geohash, source and confidence hundredth |

The notebook needs the network: it queries S3 and downloads Lesotho (250 MB) into `~/.cache/open-buildings`, or wherever `OPEN_BUILDINGS_CACHE` points. `python open_buildings.py` rebuilds the extract and `python open_buildings.py brazil` the three Brazil tables (the geohash scan reads about 2 GB). Tested with DuckDB 2.0.1; the spatial extension installs itself on first use.

```
python -m pytest projects/04-open-buildings-duckdb
```

Data: [Google Open Buildings](https://sites.research.google/open-buildings/) (CC BY 4.0 and ODbL), [Microsoft Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints) (ODbL), merged by [VIDA](https://source.coop/vida/google-microsoft-open-buildings); Lesotho outline from [geoBoundaries](https://www.geoboundaries.org/) (ODbL).
