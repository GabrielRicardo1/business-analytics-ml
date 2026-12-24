import numpy as np
import pandas as pd
import pytest
from matplotlib.path import Path as Ring
from scipy import stats
from statsmodels.stats.proportion import confint_proportions_2indep, proportion_confint, proportions_ztest

import geo_ab


@pytest.fixture(scope="module")
def campaign():
    return geo_ab.locate(geo_ab.load_campaign(), geo_ab.load_countries())


def square(x0, y0, size):
    return Ring(np.array([[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]))


def test_loader_renames_and_keeps_every_row(campaign):
    assert len(campaign) == 1000
    assert campaign["user_id"].is_unique
    assert set(campaign["group"]) == {"A", "B"}
    assert set(campaign["converted"]) == {0, 1}


def test_locate_respects_holes():
    countries = [("Ring", "Testland", [[square(0, 0, 10), square(4, 4, 2)]])]
    pts = pd.DataFrame({"lon": [1.0, 5.0, 20.0], "lat": [1.0, 5.0, 20.0]})
    out = geo_ab.locate(pts, countries)
    assert out["continent"].tolist() == ["Testland", geo_ab.OCEAN, geo_ab.OCEAN]


def test_known_places_land_on_the_right_continent():
    places = pd.DataFrame({"lon": [-46.6, 2.35, 139.7, -100.0, -30.0], "lat": [-23.5, 48.85, 35.7, 40.0, 0.0]})
    out = geo_ab.locate(places, geo_ab.load_countries())
    assert out["continent"].tolist() == ["South America", "Europe", "Asia", "North America", geo_ab.OCEAN]
    assert out["country"].iloc[0] == "Brazil"


def test_most_users_are_at_sea(campaign):
    counts = campaign["continent"].value_counts()
    assert counts[geo_ab.OCEAN] == 670
    assert counts["Antarctica"] == 94


def test_wilson_matches_statsmodels():
    low, high = geo_ab.wilson_interval(147, 490)
    ref = proportion_confint(147, 490, method="wilson")
    assert low == pytest.approx(ref[0]) and high == pytest.approx(ref[1])


def test_two_proportions_matches_statsmodels():
    res = geo_ab.two_proportions(161, 510, 147, 490)
    z, p = proportions_ztest([161, 147], [510, 490])
    low, high = confint_proportions_2indep(161, 510, 147, 490, method="newcomb")
    assert res["z"] == pytest.approx(z)
    assert res["p"] == pytest.approx(p)
    assert (res["low"], res["high"]) == pytest.approx((low, high))


def test_power_is_alpha_with_no_difference_and_grows_with_n():
    assert geo_ab.power(0.3, 0.3, 500, 500) == pytest.approx(0.05)
    assert geo_ab.power(0.3, 0.35, 2000, 2000) > geo_ab.power(0.3, 0.35, 500, 500)


def test_mde_and_sample_size_agree():
    lift = geo_ab.minimum_detectable_lift(0.30, 490, 510)
    assert 0.08 < lift < 0.09
    n = geo_ab.sample_size(0.30, 0.05)
    assert geo_ab.power(0.30, 0.35, n, n) == pytest.approx(0.8, abs=0.01)


def test_permutation_chi2_matches_scipy(campaign):
    res = geo_ab.permutation_test(campaign["continent"], campaign["converted"], n_perm=2000)
    table = pd.crosstab(campaign["continent"], campaign["converted"])
    chi2, p, dof, _ = stats.chi2_contingency(table)
    assert res["chi2"] == pytest.approx(chi2)
    assert res["p_asymptotic"] == pytest.approx(p)
    assert res["dof"] == dof
    assert abs(res["p_permutation"] - p) < 0.03


def test_permutation_finds_a_real_difference():
    rng = np.random.default_rng(1)
    labels = np.repeat(["north", "south"], 400)
    y = np.r_[rng.binomial(1, 0.2, 400), rng.binomial(1, 0.4, 400)]
    res = geo_ab.permutation_test(labels, y, n_perm=2000)
    assert res["p_permutation"] < 0.001


def test_course_numbers_reproduced(campaign):
    res = geo_ab.course_tests(campaign)
    assert res["ttest"] == pytest.approx(0.5916193377768858)
    assert res["mannwhitney"] == pytest.approx(0.5914621529131736)
    assert res["shapiro_a"] < 1e-30


def test_levene_on_zeros_and_ones_is_the_t_test(campaign):
    # scipy centres Levene on the median; with fewer than half converting the median is 0,
    # so |x - median| is x itself and Levene becomes the t test on the outcome
    res = geo_ab.course_tests(campaign)
    assert res["levene"] == pytest.approx(res["ttest"], rel=1e-9)


def test_mann_whitney_on_zeros_and_ones_is_the_chi2(campaign):
    res = geo_ab.course_tests(campaign)
    table = pd.crosstab(campaign["group"], campaign["converted"])
    p = stats.chi2_contingency(table, correction=False)[1]
    assert res["mannwhitney_no_cc"] == pytest.approx(p, rel=1e-3)


def test_shapiro_rejects_any_binary_sample():
    rng = np.random.default_rng(2)
    assert all(stats.shapiro(rng.binomial(1, 0.3, n)).pvalue < 0.001 for n in (50, 200, 1000))
