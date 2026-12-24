"""Conversion by group and by location for the course's geo campaign data."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as Ring
from scipy import optimize, stats

DATA = Path(__file__).parent / "data"
OCEAN = "Ocean"


def load_campaign(path=None):
    df = pd.read_csv(path or DATA / "campaign.csv")
    df = df.rename(columns={"usuario_id": "user_id", "grupo": "group", "latitude": "lat",
                            "longitude": "lon", "conversao": "converted"})
    return df[["user_id", "group", "lat", "lon", "converted"]]


def load_countries(path=None):
    """Natural Earth 1:110m countries as (name, continent, polygons); a polygon is a list of rings, holes after the first."""
    gj = json.loads(Path(path or DATA / "countries_110m.geojson").read_text(encoding="utf-8"))
    out = []
    for f in gj["features"]:
        geom = f["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        rings = [[Ring(np.asarray(r)) for r in poly] for poly in polys]
        out.append((f["properties"]["name"], f["properties"]["continent"], rings))
    return out


def locate(df, countries):
    """Add country and continent columns; points on no polygon get continent 'Ocean'."""
    pts = df[["lon", "lat"]].to_numpy()
    country = np.full(len(df), "", dtype=object)
    continent = np.full(len(df), OCEAN, dtype=object)
    for name, cont, polys in countries:
        for outer, *holes in polys:
            inside = outer.contains_points(pts)
            for hole in holes:
                inside &= ~hole.contains_points(pts)
            country[inside] = name
            continent[inside] = cont
    return df.assign(country=country, continent=continent)


def wilson_interval(k, n, alpha=0.05):
    k, n = np.asarray(k, float), np.asarray(n, float)
    z = stats.norm.ppf(1 - alpha / 2)
    p = k / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return centre - half, centre + half


def conversion_by(df, col):
    g = df.groupby(col, observed=True)["converted"].agg(n="size", conversions="sum")
    g["rate"] = g["conversions"] / g["n"]
    g["low"], g["high"] = wilson_interval(g["conversions"], g["n"])
    return g


def two_proportions(k1, n1, k2, n2, alpha=0.05):
    """Pooled z test for p1 - p2 with Newcombe's hybrid score interval."""
    p1, p2 = k1 / n1, k2 / n2
    pooled = (k1 + k2) / (n1 + n2)
    z = (p1 - p2) / np.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    l1, u1 = wilson_interval(k1, n1, alpha)
    l2, u2 = wilson_interval(k2, n2, alpha)
    d = p1 - p2
    low = d - np.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    high = d + np.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return {"diff": d, "z": z, "p": 2 * stats.norm.sf(abs(z)), "low": float(low), "high": float(high)}


def power(p1, p2, n1, n2, alpha=0.05):
    """Power of the two-sided two-proportion z test (normal approximation)."""
    se = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    za = stats.norm.ppf(1 - alpha / 2)
    shift = np.abs(p2 - p1) / se
    return stats.norm.cdf(shift - za) + stats.norm.cdf(-shift - za)


def minimum_detectable_lift(p, n1, n2, target=0.8, alpha=0.05):
    """Smallest increase over p that the test finds with the target power."""
    return optimize.brentq(lambda d: power(p, p + d, n1, n2, alpha) - target, 1e-6, 1 - p - 1e-6)


def sample_size(p, lift, target=0.8, alpha=0.05):
    """Users per group to detect p -> p + lift."""
    q = p + lift
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(target)
    mean = (p + q) / 2
    n = (za * np.sqrt(2 * mean * (1 - mean)) + zb * np.sqrt(p * (1 - p) + q * (1 - q))) ** 2 / lift**2
    return int(np.ceil(n))


def _chi2(counts, totals, overall):
    expected = totals * overall
    return (((counts - expected) ** 2) / expected + ((counts - expected) ** 2) / (totals - expected)).sum(axis=-1)


def permutation_test(labels, outcome, n_perm=20_000, seed=0):
    """Chi-square of independence between a categorical label and a 0/1 outcome.

    Returns the statistic, the asymptotic p-value, the permutation p-value, and the
    permutation p-value of the largest single-category deviation (|z| of one
    category against the rest), which is what someone picking the most striking
    region would be looking at.
    """
    codes, _ = pd.factorize(pd.Series(labels))
    y = np.asarray(outcome, np.int8)
    totals = np.bincount(codes).astype(float)
    n, overall = len(y), y.mean()

    def stats_for(ys):
        counts = np.stack([np.bincount(codes, weights=row, minlength=len(totals)) for row in ys])
        chi = _chi2(counts, totals, overall)
        rest_n = n - totals
        rest_rate = (ys.sum(axis=1, keepdims=True) - counts) / rest_n
        se = np.sqrt(overall * (1 - overall) * (1 / totals + 1 / rest_n))
        zmax = np.abs((counts / totals - rest_rate) / se).max(axis=1)
        return chi, zmax

    chi_obs, z_obs = stats_for(y[None, :])
    rng = np.random.default_rng(seed)
    perms = np.stack([rng.permutation(y) for _ in range(n_perm)])
    chi_null, z_null = stats_for(perms)
    dof = len(totals) - 1
    return {
        "chi2": float(chi_obs[0]),
        "dof": dof,
        "p_asymptotic": float(stats.chi2.sf(chi_obs[0], dof)),
        "p_permutation": float((1 + (chi_null >= chi_obs[0] - 1e-12).sum()) / (n_perm + 1)),
        "max_z": float(z_obs[0]),
        "p_max_z": float((1 + (z_null >= z_obs[0] - 1e-12).sum()) / (n_perm + 1)),
    }


def smooth_location_test(df, knots=4):
    """Likelihood-ratio test of a logistic model with spline terms in latitude and longitude against the constant model."""
    import statsmodels.formula.api as smf

    full = smf.logit(f"converted ~ bs(lat, df={knots}) + bs(lon, df={knots})", df).fit(disp=0)
    lr = 2 * (full.llf - full.llnull)
    return {"lr": float(lr), "dof": int(full.df_model), "p": float(stats.chi2.sf(lr, full.df_model))}


def course_tests(df):
    """The tests the course notebook runs on the 0/1 column, in the same scipy calls."""
    a = df.loc[df["group"] == "A", "converted"]
    b = df.loc[df["group"] == "B", "converted"]
    return {
        "shapiro_a": stats.shapiro(a).pvalue,
        "shapiro_b": stats.shapiro(b).pvalue,
        "levene": stats.levene(a, b).pvalue,
        "levene_mean": stats.levene(a, b, center="mean").pvalue,
        "ttest": stats.ttest_ind(a, b).pvalue,
        "mannwhitney": stats.mannwhitneyu(a, b).pvalue,
        "mannwhitney_no_cc": stats.mannwhitneyu(a, b, use_continuity=False).pvalue,
    }
