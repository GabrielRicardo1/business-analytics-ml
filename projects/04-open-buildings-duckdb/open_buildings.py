"""Querying the merged Google-Microsoft Open Buildings dataset with DuckDB.

The dataset (VIDA, on Source Cooperative) is GeoParquet on a public S3 bucket,
one folder per country, split into files by S2 cell. Every row carries a
`bbox` struct and the files are sorted by geohash, so the row-group statistics
on `bbox` let DuckDB skip most of a country when the query has a bounding box.

Everything that needs the network takes a connection made with
`connect(remote=True)`. The tests only use the extract in data/.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
DATA = HERE / "data"

BUCKET = "s3://us-west-2.opendata.source.coop"
MERGED = BUCKET + "/vida/google-microsoft-open-buildings/geoparquet/by_country_s2/country_iso={iso3}/*.parquet"
GOOGLE_V3 = BUCKET + "/google-research-open-buildings/geoparquet-by-country/country_iso={iso2}/{iso2}.parquet"
THRESHOLDS_URL = "https://storage.googleapis.com/open-buildings-data/v3/score_thresholds_s2_level_4.csv"

# limites.geojson from the course: a 3 x 2.3 km box inside Maseru, Lesotho.
COURSE_AOI = (27.492479555568025, -29.357824001576134, 27.523530369196408, -29.3373975037322)

# Belo Horizonte municipality, rounded outwards.
BELO_HORIZONTE = (-44.063, -20.060, -43.857, -19.776)

EXTRACT_FILES = {
    "merged": DATA / "maseru_merged.parquet",
    "google_v3": DATA / "maseru_google_v3.parquet",
}
THRESHOLDS = DATA / "score_thresholds_s2_level_4.csv"
BRAZIL_ROW_GROUPS = DATA / "brazil_row_groups.parquet"
BRAZIL_COLUMNS = DATA / "brazil_columns.csv"
BRAZIL_GEOHASH4 = DATA / "brazil_geohash4.parquet"

# Whole-country files (Lesotho is about 250 MB) stay out of the repository.
CACHE = Path(os.environ.get("OPEN_BUILDINGS_CACHE", Path.home() / ".cache" / "open-buildings"))


def connect(remote: bool = False, database: str = ":memory:") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database)
    con.execute("SET enable_progress_bar = false")
    con.install_extension("spatial")
    con.load_extension("spatial")
    # DuckDB 2.0 refuses spheroid functions until the axis order is stated.
    con.execute("SET geometry_always_xy = true")
    if remote:
        con.install_extension("httpfs")
        con.load_extension("httpfs")
        con.execute("SET s3_region = 'us-west-2'")
    return con


def merged_path(iso3: str) -> str:
    return MERGED.format(iso3=iso3.upper())


def google_v3_path(iso2: str) -> str:
    return GOOGLE_V3.format(iso2=iso2.upper())


def bbox_filter(bbox: tuple[float, float, float, float], column: str = "bbox") -> str:
    """WHERE clause on the bbox struct; this is what DuckDB can push into the row-group stats."""
    xmin, ymin, xmax, ymax = bbox
    return (f"{column}.xmax >= {xmin} AND {column}.xmin <= {xmax} "
            f"AND {column}.ymax >= {ymin} AND {column}.ymin <= {ymax}")


def envelope(bbox: tuple[float, float, float, float]) -> str:
    return "ST_MakeEnvelope({}, {}, {}, {})".format(*bbox)


GEOHASH_ALPHABET = "0123456789bcdefghjkmnpqrstuvwxyz"


def geohash_bounds(code: str) -> tuple[float, float, float, float]:
    """(xmin, ymin, xmax, ymax) of a geohash cell. The spatial extension has no decoder."""
    lon, lat = [-180.0, 180.0], [-90.0, 90.0]
    even = True
    for ch in code:
        bits = GEOHASH_ALPHABET.index(ch)
        for shift in range(4, -1, -1):
            rng = lon if even else lat
            mid = (rng[0] + rng[1]) / 2
            if bits >> shift & 1:
                rng[0] = mid
            else:
                rng[1] = mid
            even = not even
    return lon[0], lat[0], lon[1], lat[1]


def utm_epsg(lon: float, lat: float) -> str:
    zone = int(math.floor((lon + 180) / 6)) + 1
    return f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"


# --- row groups -------------------------------------------------------------

def row_group_stats(con, source: str) -> pd.DataFrame:
    """One row per row group: rows, compressed bytes and the min/max of the bbox fields."""
    return con.execute(f"""
        SELECT file_name, row_group_id,
               any_value(row_group_num_rows) AS n_rows,
               sum(total_compressed_size) AS bytes,
               max(stats_min) FILTER (path_in_schema = 'bbox, xmin')::DOUBLE AS xmin,
               max(stats_min) FILTER (path_in_schema = 'bbox, ymin')::DOUBLE AS ymin,
               max(stats_max) FILTER (path_in_schema = 'bbox, xmax')::DOUBLE AS xmax,
               max(stats_max) FILTER (path_in_schema = 'bbox, ymax')::DOUBLE AS ymax
        FROM parquet_metadata('{source}')
        GROUP BY ALL
    """).df()


def row_groups_touching(stats: pd.DataFrame, bbox) -> pd.DataFrame:
    """Row groups whose bbox statistics overlap `bbox`: the ones a filtered scan has to read."""
    xmin, ymin, xmax, ymax = bbox
    hit = (stats.xmax >= xmin) & (stats.xmin <= xmax) & (stats.ymax >= ymin) & (stats.ymin <= ymax)
    return stats[hit]


def read_table(path) -> pd.DataFrame:
    """A parquet or CSV file as a DataFrame, read by DuckDB (pyarrow not needed)."""
    return duckdb.sql(f"SELECT * FROM '{Path(path).as_posix()}'").df()


def pruning_summary(stats: pd.DataFrame, bbox) -> dict:
    hit = row_groups_touching(stats, bbox)
    return {
        "row_groups": len(hit),
        "row_groups_total": len(stats),
        "rows": int(hit.n_rows.sum()),
        "bytes": int(hit.bytes.sum()),
        "bytes_total": int(stats.bytes.sum()),
        "files": hit.file_name.nunique(),
    }


# --- the course's AOI comparison ---------------------------------------------

def course_aoi_counts(con, merged: str, google_v3: str, aoi=COURSE_AOI) -> dict:
    """The three counts of the course notebook (clipped merged, clipped Google V3,
    merged footprints that touch no Google V3 footprint), with the same SQL."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE aoi AS SELECT {envelope(aoi)} AS geom")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE m_clip AS
        SELECT ST_Intersection(b.geometry, a.geom) AS geom, b.bf_source
        FROM {merged} b, aoi a WHERE ST_Intersects(b.geometry, a.geom)""")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE g_clip AS
        SELECT ST_Intersection(b.geometry, a.geom) AS geom
        FROM {google_v3} b, aoi a WHERE ST_Intersects(b.geometry, a.geom)""")
    one = lambda sql: con.execute(sql).fetchone()[0]
    return {
        "merged": one("SELECT count(*) FROM m_clip"),
        "google_v3": one("SELECT count(*) FROM g_clip"),
        "merged_microsoft": one("SELECT count(*) FROM m_clip WHERE bf_source = 'microsoft'"),
        "no_intersection": one("""
            SELECT count(*) FROM m_clip m
            WHERE NOT EXISTS (SELECT 1 FROM g_clip g WHERE ST_Intersects(m.geom, g.geom))"""),
    }


# --- comparing the two Google copies -------------------------------------------

def match_google_versions(con, merged: str, google_v3: str) -> dict:
    """Pair the Google rows of the merged file with the original V3 file.

    The coordinates differ in the last digits (around 1e-15 degrees), so WKB
    equality finds nothing. First pass: centroid to 1e-7 degrees, area and
    confidence. Rows left over that still intersect with the same confidence are
    the same building whose rounding fell on the other side of the 7th decimal.
    """
    key = ("round(ST_X(ST_Centroid(geometry)), 7) AS cx, round(ST_Y(ST_Centroid(geometry)), 7) AS cy, "
           "round(area_in_meters, 3) AS a, confidence AS c, geometry")
    con.execute(f"CREATE OR REPLACE TEMP TABLE gv AS SELECT {key} FROM {google_v3}")
    con.execute(f"CREATE OR REPLACE TEMP TABLE gm AS SELECT {key} FROM {merged} WHERE bf_source = 'google'")
    con.execute("CREATE OR REPLACE TEMP TABLE gv_left AS SELECT * FROM gv ANTI JOIN gm USING (cx, cy, a, c)")
    con.execute("CREATE OR REPLACE TEMP TABLE gm_left AS SELECT * FROM gm ANTI JOIN gv USING (cx, cy, a, c)")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE pairs AS
        SELECT v.cx, v.cy, m.cx AS mcx, m.cy AS mcy FROM gv_left v JOIN gm_left m
        ON ST_Intersects(v.geometry, m.geometry) AND v.c = m.c""")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE only_v3 AS
        SELECT * FROM gv_left v ANTI JOIN pairs p ON v.cx = p.cx AND v.cy = p.cy""")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE only_merged AS
        SELECT * FROM gm_left m ANTI JOIN pairs p ON m.cx = p.mcx AND m.cy = p.mcy""")
    one = lambda sql: con.execute(sql).fetchone()[0]
    n_v3, n_m = one("SELECT count(*) FROM gv"), one("SELECT count(*) FROM gm")
    return {
        "google_v3": n_v3,
        "merged_google": n_m,
        "exact_key": n_v3 - one("SELECT count(*) FROM gv_left"),
        "rounding_pairs": one("SELECT count(*) FROM pairs"),
        "only_v3": one("SELECT count(*) FROM only_v3"),
        "only_merged": one("SELECT count(*) FROM only_merged"),
    }


# --- Microsoft footprints that repeat a Google one --------------------------------
#
# The merge drops a Microsoft footprint only when it intersects a Google one. When
# the two imagery sources are misregistered by more than a building's width, the
# same roof traced by both models does not intersect and both copies stay. The
# signature: Microsoft footprints sit next to a Google footprint of the same shape,
# and the offset points the same way across a whole neighbourhood. Real neighbours
# have offsets in every direction.

def project(con, merged: str, epsg: str, table: str = "proj") -> None:
    """Footprints in a metric CRS, with a row id and a 5-letter geohash cell (about 5 x 5 km)."""
    con.execute(f"""
        CREATE OR REPLACE TABLE {table} AS
        SELECT row_number() OVER (ORDER BY geohash, bf_source, area_in_meters, confidence) AS id,
               bf_source, confidence, area_in_meters, left(geohash, 5) AS cell,
               ST_Transform(geometry, 'EPSG:4326', '{epsg}') AS g
        FROM {merged}""")


def near_pairs(con, source: str, max_gap_m: float = 1.0, table: str = "proj") -> pd.DataFrame:
    """Each `source` footprint and its nearest other Google footprint, when that one is
    at most `max_gap_m` away but not touching. `dx`, `dy` go from the centroid of the
    footprint to the centroid of its neighbour; `shape_iou` is the overlap of the two
    shapes once the centroids are made to coincide.

    The candidate pairs are materialised first: an `a.id <> b.id` in the join itself
    (or ST_DWithin instead of buffer + ST_Intersects) turns the spatial join into a
    nested loop.
    """
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _cand AS
        SELECT a.id AS aid, b.id AS bid
        FROM (SELECT id, ST_Buffer(g, {max_gap_m}) AS bg FROM {table} WHERE bf_source = '{source}') a
        JOIN (SELECT id, g FROM {table} WHERE bf_source = 'google') b ON ST_Intersects(a.bg, b.g)""")
    return con.execute(f"""
        WITH p AS (
            SELECT c.aid, c.bid, a.cell, a.g AS ag, b.g AS bg, ST_Distance(a.g, b.g) AS gap
            FROM _cand c JOIN {table} a ON a.id = c.aid JOIN {table} b ON b.id = c.bid),
        best AS (
            SELECT * FROM p QUALIFY row_number() OVER (PARTITION BY aid ORDER BY aid = bid, gap) = 1),
        v AS (
            SELECT aid, bid, cell, gap, ag, bg,
                   ST_X(ST_Centroid(bg)) - ST_X(ST_Centroid(ag)) AS dx,
                   ST_Y(ST_Centroid(bg)) - ST_Y(ST_Centroid(ag)) AS dy
            FROM best WHERE aid <> bid AND gap > 0)
        SELECT aid, bid, cell, gap, dx, dy,
               ST_Area(ST_Intersection(ST_Translate(ag, dx, dy), bg))
                 / ST_Area(ST_Union(ST_Translate(ag, dx, dy), bg)) AS shape_iou
        FROM v""").df()


def direction_consistency(pairs: pd.DataFrame, min_pairs: int = 10) -> pd.DataFrame:
    """Per cell, the length of the mean unit offset vector (1 = all pairs point the
    same way). For n random directions it would be around sqrt(pi / 4n)."""
    d = np.hypot(pairs.dx, pairs.dy)
    u = pd.DataFrame({"cell": pairs.cell.to_numpy(), "ux": (pairs.dx / d).to_numpy(), "uy": (pairs.dy / d).to_numpy(),
                      "dx": pairs.dx.to_numpy(), "dy": pairs.dy.to_numpy()})
    out = u.groupby("cell").agg(n=("ux", "size"), mx=("ux", "mean"), my=("uy", "mean"),
                                dx=("dx", "median"), dy=("dy", "median"))
    out["R"] = np.hypot(out.mx, out.my)
    out["R_random"] = np.sqrt(np.pi / 4 / out.n)
    return out[out.n >= min_pairs].drop(columns=["mx", "my"]).reset_index()


def cell_shifts(pairs: pd.DataFrame, min_iou: float = 0.7, min_pairs: int = 10, min_R: float = 0.7) -> pd.DataFrame:
    """The misregistration vector of each cell where Microsoft-to-Google offsets agree:
    median offset of the look-alike pairs, kept only if their directions line up."""
    c = direction_consistency(pairs[pairs.shape_iou > min_iou], min_pairs)
    return c[c.R >= min_R][["cell", "n", "dx", "dy", "R"]].reset_index(drop=True)


def shifted_matches(con, shifts: pd.DataFrame, sign: float = 1.0, ids: str | None = None,
                    table: str = "proj") -> pd.DataFrame:
    """Move the Microsoft footprints of each cell by its vector (times `sign`) and
    keep, for each one that lands on a Google footprint, the best IoU. `sign=-1`
    is the control: the same distance the wrong way."""
    con.register("_shifts", shifts)
    only = f"AND ({ids})" if ids else ""
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _moved AS
        SELECT p.id, ST_Translate(p.g, {sign} * s.dx, {sign} * s.dy) AS g
        FROM {table} p JOIN _shifts s USING (cell)
        WHERE p.bf_source = 'microsoft' {only}""")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _hits AS
        SELECT m.id AS mid, b.id AS bid FROM _moved m
        JOIN (SELECT id, g FROM {table} WHERE bf_source = 'google') b ON ST_Intersects(m.g, b.g)""")
    out = con.execute(f"""
        SELECT h.mid AS id, max(ST_Area(ST_Intersection(m.g, b.g)) / ST_Area(ST_Union(m.g, b.g))) AS iou
        FROM _hits h JOIN _moved m ON m.id = h.mid JOIN {table} b ON b.id = h.bid
        GROUP BY h.mid""").df()
    con.unregister("_shifts")
    return out


def duplicate_estimate(con, min_iou: float = 0.5, holdout: bool = True, table: str = "proj") -> dict:
    """Microsoft footprints that land on a Google footprint once moved by their cell's
    vector, against the same move the wrong way. With `holdout`, the vectors come from
    the even ids and the count from the odd ids, so the footprints that set a vector
    are not the ones counted with it."""
    pairs = near_pairs(con, "microsoft", table=table)
    shifts = cell_shifts(pairs[pairs.aid % 2 == 0] if holdout else pairs)
    ids = "p.id % 2 = 1" if holdout else None
    con.register("_cells", shifts[["cell"]])
    counted = con.execute(f"""SELECT count(*) FROM {table} p JOIN _cells USING (cell)
                              WHERE bf_source = 'microsoft' {'AND ' + ids if ids else ''}""").fetchall()[0][0]
    con.unregister("_cells")
    fwd = shifted_matches(con, shifts, 1, ids, table)
    back = shifted_matches(con, shifts, -1, ids, table)
    return {
        "cells": len(shifts),
        "microsoft_in_cells": counted,
        "match_shift": int((fwd.iou > min_iou).sum()),
        "match_opposite": int((back.iou > min_iou).sum()),
    }


# --- confidence thresholds -----------------------------------------------------

def load_thresholds(con, path=THRESHOLDS, table: str = "thresholds") -> None:
    """Google's per-S2-cell (level 4) score thresholds for 80/85/90% estimated precision."""
    con.execute(f"""
        CREATE OR REPLACE TABLE {table} AS
        SELECT s2_token, ST_GeomFromText(geometry) AS geom,
               "confidence_threshold_80%_precision" AS t80,
               "confidence_threshold_85%_precision" AS t85,
               "confidence_threshold_90%_precision" AS t90,
               building_count, num_samples
        FROM read_csv('{Path(path).as_posix()}', types = {{'s2_token': 'VARCHAR'}})""")


def brazil_precision(con, geohash4=BRAZIL_GEOHASH4, thresholds: str = "thresholds") -> pd.DataFrame:
    """Google buildings per 4-character geohash cell (about 39 x 20 km) and how many
    clear the 80% and 90% precision thresholds of the S2 cell under its centre.

    Confidence is stored in hundredths (floor), so each count comes as a lower and an
    upper bound: a building at 0.847 sits in the 0.84 bin, and a 0.845 threshold
    cannot tell where inside the bin it falls.
    """
    counts = con.execute(f"SELECT * FROM '{Path(geohash4).as_posix()}'").df()
    cells = pd.DataFrame({"gh4": counts.gh4.unique()})
    bounds = cells.gh4.map(geohash_bounds)
    cells["x"] = [(b[0] + b[2]) / 2 for b in bounds]
    cells["y"] = [(b[1] + b[3]) / 2 for b in bounds]
    con.register("_gh_cells", cells)
    con.register("_gh_counts", counts)
    out = con.execute(f"""
        WITH cell AS (
            SELECT c.gh4, c.x, c.y, t.s2_token, t.t80, t.t90
            FROM _gh_cells c LEFT JOIN {thresholds} t ON ST_Intersects(t.geom, ST_Point(c.x, c.y)))
        SELECT cell.gh4, any_value(cell.x) AS x, any_value(cell.y) AS y, any_value(cell.s2_token) AS s2_token,
               sum(n) FILTER (bf_source = 'google') AS google,
               sum(n) FILTER (bf_source = 'microsoft') AS microsoft,
               sum(n) FILTER (bf_source = 'google' AND conf_pct / 100 >= t80) AS p80_low,
               sum(n) FILTER (bf_source = 'google' AND (conf_pct + 1) / 100 > t80) AS p80_high,
               sum(n) FILTER (bf_source = 'google' AND conf_pct / 100 >= t90) AS p90_low,
               sum(n) FILTER (bf_source = 'google' AND (conf_pct + 1) / 100 > t90) AS p90_high
        FROM _gh_counts JOIN cell USING (gh4)
        GROUP BY cell.gh4""").df()
    con.unregister("_gh_cells")
    con.unregister("_gh_counts")
    return out.fillna({c: 0 for c in ["google", "microsoft", "p80_low", "p80_high", "p90_low", "p90_high"]})


def precision_counts(con, merged: str, thresholds: str = "thresholds") -> pd.DataFrame:
    """Google buildings per S2 cell and how many clear each precision threshold.

    Microsoft rows have no confidence at all; they are counted apart, because
    `WHERE confidence >= x` silently drops every one of them.
    """
    return con.execute(f"""
        SELECT t.s2_token, t.t80, t.t85, t.t90, t.num_samples,
               count(*) FILTER (b.bf_source = 'google') AS google,
               count(*) FILTER (b.bf_source = 'google' AND b.confidence >= t.t80) AS google_p80,
               count(*) FILTER (b.bf_source = 'google' AND b.confidence >= t.t85) AS google_p85,
               count(*) FILTER (b.bf_source = 'google' AND b.confidence >= t.t90) AS google_p90,
               count(*) FILTER (b.bf_source = 'microsoft') AS microsoft
        FROM (SELECT bf_source, confidence, ST_Centroid(geometry) AS c FROM {merged}) b
        JOIN {thresholds} t ON ST_Intersects(t.geom, b.c)
        GROUP BY ALL ORDER BY google DESC""").df()


# --- downloads and aggregates ------------------------------------------------

def _download(url: str, path: Path) -> Path:
    import urllib.request
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, path)
    return path


def fetch_lesotho(con) -> dict[str, str]:
    """Lesotho from both releases, the thresholds CSV and the geoBoundaries ADM0
    outline, downloaded once into CACHE. Returns quoted paths ready for SQL."""
    files = {"merged": (CACHE / "lso_merged.parquet", merged_path("LSO")),
             "google_v3": (CACHE / "lso_google_v3.parquet", google_v3_path("LS"))}
    for path, source in files.values():
        if not path.exists():
            CACHE.mkdir(parents=True, exist_ok=True)
            con.execute(f"COPY (SELECT * FROM '{source}') TO '{path.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    out = {k: path for k, (path, _) in files.items()}
    out["thresholds"] = _download(THRESHOLDS_URL, CACHE / "score_thresholds_s2_level_4.csv")
    adm0 = CACHE / "lso_ADM0.geojson"
    if not adm0.exists():
        import json
        import urllib.request
        meta = json.load(urllib.request.urlopen("https://www.geoboundaries.org/api/current/gbOpen/LSO/ADM0/"))
        _download(meta["gjDownloadURL"], adm0)
    out["adm0"] = adm0
    return {k: f"'{v.as_posix()}'" for k, v in out.items()}


def brazil_aggregates(con) -> None:
    """The three small Brazil tables in data/. The geohash scan reads about 2 GB."""
    src = merged_path("BRA")
    stats = row_group_stats(con, src)
    con.register("_stats", stats)
    con.execute(f"COPY _stats TO '{BRAZIL_ROW_GROUPS.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    con.unregister("_stats")
    con.execute(f"""
        COPY (SELECT path_in_schema AS column_path, sum(total_compressed_size) AS bytes
              FROM parquet_metadata('{src}') GROUP BY 1 ORDER BY 2 DESC)
        TO '{BRAZIL_COLUMNS.as_posix()}' (HEADER)""")
    con.execute(f"""
        COPY (SELECT left(geohash, 4) AS gh4, bf_source, floor(confidence * 100)::INT AS conf_pct,
                     count(*) AS n
              FROM '{src}' GROUP BY ALL ORDER BY ALL)
        TO '{BRAZIL_GEOHASH4.as_posix()}' (FORMAT parquet, COMPRESSION zstd)""")


# --- extract for the tests -----------------------------------------------------

def build_extract() -> None:
    """Write data/: the footprints touching the course AOI in both releases, plus
    Google's threshold table."""
    con = connect(remote=True)
    src = fetch_lesotho(con)
    DATA.mkdir(exist_ok=True)
    aoi = envelope(COURSE_AOI)
    con.execute(f"""
        COPY (SELECT bf_source, confidence, area_in_meters, geohash, geometry FROM {src['merged']}
              WHERE {bbox_filter(COURSE_AOI)} AND ST_Intersects(geometry, {aoi}) ORDER BY geohash)
        TO '{EXTRACT_FILES["merged"].as_posix()}' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"""
        COPY (SELECT confidence, area_in_meters, geometry FROM {src['google_v3']}
              WHERE ST_Intersects(geometry, {aoi}) ORDER BY full_plus_code)
        TO '{EXTRACT_FILES["google_v3"].as_posix()}' (FORMAT parquet, COMPRESSION zstd)""")
    import shutil
    shutil.copyfile(src["thresholds"].strip("'"), THRESHOLDS)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["brazil"]:
        brazil_aggregates(connect(remote=True))
    else:
        build_extract()
