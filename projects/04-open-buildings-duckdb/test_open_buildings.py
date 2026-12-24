import numpy as np
import pandas as pd
import pytest

import open_buildings as ob

MERGED = f"'{ob.EXTRACT_FILES['merged'].as_posix()}'"
GOOGLE_V3 = f"'{ob.EXTRACT_FILES['google_v3'].as_posix()}'"
MASERU_UTM = ob.utm_epsg(27.5, -29.35)


@pytest.fixture(scope="module")
def con():
    c = ob.connect()
    yield c
    c.close()


def one(con, sql):
    return con.execute(sql).fetchone()[0]


def test_extract_holds_what_the_course_aoi_touches(con):
    assert one(con, f"SELECT count(*) FROM {MERGED}") == 13_561
    assert one(con, f"SELECT count(*) FROM {GOOGLE_V3}") == 13_213


@pytest.fixture(scope="module")
def course(con):
    return ob.course_aoi_counts(con, MERGED, GOOGLE_V3)


def test_course_counts_come_out_the_same(course):
    counts = course
    assert counts["merged"] == 13_561
    assert counts["google_v3"] == 13_213
    assert counts["no_intersection"] == 348


def test_course_no_intersection_step_just_returns_the_microsoft_rows(con, course):
    left = one(con, """
        SELECT count(*) FROM m_clip m
        WHERE NOT EXISTS (SELECT 1 FROM g_clip g WHERE ST_Intersects(m.geom, g.geom))
          AND m.bf_source = 'microsoft'""")
    assert left == one(con, "SELECT count(*) FROM m_clip WHERE bf_source = 'microsoft'") == 348


def test_google_rows_are_the_v3_rows(con):
    r = ob.match_google_versions(con, MERGED, GOOGLE_V3)
    assert r["google_v3"] == r["merged_google"] == 13_213
    assert r["exact_key"] + r["rounding_pairs"] == 13_213
    assert r["only_v3"] == r["only_merged"] == 0


def test_byte_equality_misses_most_of_the_same_buildings(con):
    same_bytes = one(con, f"""
        SELECT count(*) FROM {GOOGLE_V3} v
        SEMI JOIN (SELECT ST_AsWKB(geometry) AS w FROM {MERGED} WHERE bf_source = 'google') m
        ON ST_AsWKB(v.geometry) = m.w""")
    assert same_bytes < 13_213 / 2


def test_no_microsoft_footprint_touches_a_google_one(con):
    assert one(con, f"""
        SELECT count(*) FROM (FROM {MERGED} WHERE bf_source = 'microsoft') m
        JOIN (FROM {MERGED} WHERE bf_source = 'google') g ON ST_Intersects(m.geometry, g.geometry)""") == 0


def test_microsoft_rows_have_no_confidence(con):
    assert one(con, f"SELECT count(confidence) FROM {MERGED} WHERE bf_source = 'microsoft'") == 0


def test_confidence_filter_silently_drops_microsoft(con):
    kept = one(con, f"SELECT count(*) FROM {MERGED} WHERE confidence >= 0.65 AND bf_source = 'microsoft'")
    assert kept == 0
    # every Google row is already at or above the V3 floor
    assert one(con, f"SELECT min(confidence) FROM {MERGED}") >= 0.65


def test_no_building_in_the_aoi_reaches_the_90_percent_threshold(con):
    ob.load_thresholds(con)
    cells = ob.precision_counts(con, MERGED)
    assert list(cells.s2_token) == ["1e9"]
    row = cells.iloc[0]
    assert row.t90 == pytest.approx(0.976)
    assert row.google == 13_213 and row.microsoft == 348
    assert row.google_p90 == 0
    assert row.google_p90 <= row.google_p85 <= row.google_p80 <= row.google


def test_aoi_microsoft_footprints_are_not_shifted_copies(con):
    ob.project(con, MERGED, MASERU_UTM)
    pairs = ob.near_pairs(con, "microsoft")
    assert len(pairs) == 53
    assert (pairs.gap > 0).all() and (pairs.gap <= 1).all()
    assert ob.cell_shifts(pairs).empty


@pytest.fixture()
def shifted_town(con):
    """Google: a 20 x 20 grid of 8 x 6 m roofs, 25 m apart, in one cell. Microsoft:
    every roof traced again 8.6 m east and 0.5 m north (0.6 m gap, no overlap), plus
    40 lone footprints far from any roof."""
    con.execute("""
        CREATE OR REPLACE TABLE town AS
        WITH roofs AS (SELECT i * 25.0 AS x, j * 25.0 AS y FROM range(20) a(i), range(20) b(j)),
        fp AS (
            SELECT 'google' AS bf_source, ST_MakeEnvelope(x, y, x + 8, y + 6) AS g FROM roofs
            UNION ALL
            SELECT 'microsoft', ST_MakeEnvelope(x + 8.6, y + 0.5, x + 16.6, y + 6.5) FROM roofs
            UNION ALL
            SELECT 'microsoft', ST_MakeEnvelope(1000 + i * 30, 0, 1006 + i * 30, 5) FROM range(40) c(i))
        SELECT row_number() OVER () AS id, bf_source, 0.8 AS confidence, ST_Area(g) AS area_in_meters,
               'aaaaa' AS cell, g
        FROM fp""")
    return "town"


def test_shift_is_recovered_from_look_alike_neighbours(con, shifted_town):
    pairs = ob.near_pairs(con, "microsoft", table=shifted_town)
    assert len(pairs) == 400
    assert pairs.shape_iou.min() > 0.99
    shifts = ob.cell_shifts(pairs)
    assert len(shifts) == 1
    assert shifts.dx[0] == pytest.approx(-8.6) and shifts.dy[0] == pytest.approx(-0.5)
    assert shifts.R[0] == pytest.approx(1.0)


def test_duplicate_estimate_counts_copies_and_not_the_control(con, shifted_town):
    full = ob.duplicate_estimate(con, holdout=False, table=shifted_town)
    assert full == {"cells": 1, "microsoft_in_cells": 440, "match_shift": 400, "match_opposite": 0}
    half = ob.duplicate_estimate(con, table=shifted_town)
    assert half["match_shift"] == 200 and half["match_opposite"] == 0


def test_random_directions_score_low():
    rng = np.random.default_rng(0)
    angle = rng.uniform(0, 2 * np.pi, 500)
    pairs = pd.DataFrame({"cell": "x", "dx": np.cos(angle) * 6, "dy": np.sin(angle) * 6})
    r = ob.direction_consistency(pairs)
    assert r.R[0] < 3 * r.R_random[0] < 0.2
    aligned = pairs.assign(dx=6 + rng.normal(0, 0.5, 500), dy=rng.normal(0, 0.5, 500))
    assert ob.direction_consistency(aligned).R[0] > 0.95


def test_bbox_filter_is_a_superset_of_the_exact_test(con, tmp_path):
    path = (tmp_path / "with_bbox.parquet").as_posix()
    con.execute(f"""
        COPY (SELECT *, {{'xmin': ST_XMin(geometry), 'ymin': ST_YMin(geometry),
                         'xmax': ST_XMax(geometry), 'ymax': ST_YMax(geometry)}} AS bbox
              FROM {MERGED}) TO '{path}'""")
    box = (27.50, -29.35, 27.51, -29.345)
    by_bbox = one(con, f"SELECT count(*) FROM '{path}' WHERE {ob.bbox_filter(box)}")
    exact = one(con, f"SELECT count(*) FROM '{path}' WHERE ST_Intersects(geometry, {ob.envelope(box)})")
    assert exact > 0
    assert by_bbox >= exact
    both = one(con, f"""SELECT count(*) FROM '{path}'
                        WHERE {ob.bbox_filter(box)} AND ST_Intersects(geometry, {ob.envelope(box)})""")
    assert both == exact


def test_row_group_stats_never_skip_a_matching_row(con, tmp_path):
    path = (tmp_path / "sorted.parquet").as_posix()
    con.execute(f"""
        COPY (SELECT *, {{'xmin': ST_XMin(geometry), 'ymin': ST_YMin(geometry),
                         'xmax': ST_XMax(geometry), 'ymax': ST_YMax(geometry)}} AS bbox
              FROM {MERGED} ORDER BY ST_YMin(geometry), ST_XMin(geometry))
        TO '{path}' (ROW_GROUP_SIZE 1000)""")
    stats = ob.row_group_stats(con, path)
    assert stats.n_rows.sum() == 13_561
    box = (27.50, -29.35, 27.51, -29.345)
    s = ob.pruning_summary(stats, box)
    assert s["row_groups"] < s["row_groups_total"]
    assert s["rows"] >= one(con, f"SELECT count(*) FROM '{path}' WHERE {ob.bbox_filter(box)}")


def test_row_groups_touching_uses_overlap_not_containment():
    stats = pd.DataFrame({
        "file_name": ["a", "a", "b"], "row_group_id": [0, 1, 0], "n_rows": [10, 10, 10], "bytes": [1, 1, 1],
        "xmin": [0.0, 5.0, 9.5], "ymin": [0.0, 0.0, 0.0], "xmax": [4.0, 9.0, 12.0], "ymax": [1.0, 1.0, 1.0],
    })
    hit = ob.row_groups_touching(stats, (3.5, 0.5, 10.0, 0.6))
    assert len(hit) == 3
    assert len(ob.row_groups_touching(stats, (4.5, 0, 4.9, 1))) == 0


@pytest.mark.parametrize("lon, lat, epsg", [
    (27.5, -29.35, "EPSG:32735"),      # Maseru
    (-43.94, -19.92, "EPSG:32723"),    # Belo Horizonte
    (-60.02, -3.10, "EPSG:32720"),     # Manaus
    (2.35, 48.86, "EPSG:32631"),       # Paris
])
def test_utm_epsg(lon, lat, epsg):
    assert ob.utm_epsg(lon, lat) == epsg


def test_paths():
    assert ob.merged_path("bra").endswith("country_iso=BRA/*.parquet")
    assert ob.google_v3_path("ls").endswith("country_iso=LS/LS.parquet")


def test_geohash_bounds():
    # 'ezs42' is the worked example on the geohash Wikipedia page
    xmin, ymin, xmax, ymax = ob.geohash_bounds("ezs42")
    assert (xmin + xmax) / 2 == pytest.approx(-5.603, abs=0.03)
    assert (ymin + ymax) / 2 == pytest.approx(42.605, abs=0.03)
    assert xmax - xmin == pytest.approx(360 / 2 ** 13)
    assert ymax - ymin == pytest.approx(180 / 2 ** 12)


def test_extract_geohash_agrees_with_the_geometry(con):
    # every footprint in the extract sits inside the geohash cell the dataset gave it
    rows = con.execute(f"""SELECT geohash, ST_X(ST_Centroid(geometry)), ST_Y(ST_Centroid(geometry))
                           FROM {MERGED} LIMIT 200""").fetchall()
    for code, x, y in rows:
        xmin, ymin, xmax, ymax = ob.geohash_bounds(code)
        assert xmin - 1e-3 <= x <= xmax + 1e-3 and ymin - 1e-3 <= y <= ymax + 1e-3


def test_brazil_metadata_alone_gives_the_course_row_count():
    stats = ob.read_table(ob.BRAZIL_ROW_GROUPS)
    assert stats.n_rows.sum() == 141_045_123
    assert stats.file_name.nunique() == 146
    assert stats[["xmin", "ymin", "xmax", "ymax"]].notna().all().all()


def test_belo_horizonte_touches_about_one_percent_of_brazil():
    s = ob.pruning_summary(ob.read_table(ob.BRAZIL_ROW_GROUPS), ob.BELO_HORIZONTE)
    assert s["row_groups"] == 318 and s["row_groups_total"] == 28_291
    assert s["bytes"] / s["bytes_total"] < 0.02


def test_only_bf_source_is_tiny_next_to_geometry():
    cols = pd.read_csv(ob.BRAZIL_COLUMNS).set_index("column_path").bytes
    assert cols["bf_source"] / cols.sum() < 0.001
    assert cols["geometry"] / cols.sum() > 0.5


def test_brazil_precision_bounds(con):
    ob.load_thresholds(con)
    df = ob.brazil_precision(con)
    assert df.google.sum() == 136_237_330
    assert df.microsoft.sum() == 4_807_793
    assert (df.p90_low <= df.p90_high).all() and (df.p90_high <= df.p80_high).all()
    assert (df.p80_low <= df.p80_high).all() and (df.p80_high <= df.google).all()
    # under 40% of the Google footprints clear the 90% precision threshold
    assert df.p90_high.sum() / df.google.sum() < 0.40
