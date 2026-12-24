import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

import eeg_windows as ew


@pytest.fixture(scope="module")
def df():
    return ew.load()


def test_structure(df):
    assert df.shape[0] == 11_500
    assert df.recording.nunique() == 500
    assert (df.groupby("recording").size() == 23).all()
    assert (df.groupby("recording").y.nunique() == 1).all()
    assert df.target.mean() == pytest.approx(0.2)


def test_windows_are_contiguous(df):
    # the jump between window k and k+1 is the size of an ordinary step inside a window
    rec = df.recording.iloc[0]
    signal = ew.recording(df, rec)
    assert signal.size == 23 * 178
    part = df[df.recording == rec].sort_values("position")[ew.FEATURES].to_numpy()
    seams = np.abs(part[1:, 0] - part[:-1, -1])
    inside = np.abs(np.diff(part, axis=1))
    assert np.median(seams) <= 3 * np.median(inside)


def test_split_keeps_recordings_apart(df):
    tr, va, te = ew.split_by_recording(df, seed=1)
    assert len(tr) + len(va) + len(te) == len(df)
    sets = [set(df.recording.iloc[i]) for i in (tr, va, te)]
    assert not (sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2])
    assert [len(s) for s in sets] == [350, 75, 75]
    for i in (tr, va, te):
        assert df.target.iloc[i].mean() == pytest.approx(0.2)
    assert ew.split_by_recording(df, seed=1)[2].tolist() == te.tolist()


def test_amplitude_features_ignore_shift():
    rng = np.random.default_rng(0)
    wave = np.sin(np.linspace(0, 40 * np.pi, 400)) * 100 + rng.normal(0, 5, 400)
    a = ew.amplitude_features(wave[None, :178])
    b = ew.amplitude_features(wave[None, 13:191])
    assert np.allclose(a[0, :2], b[0, :2], rtol=0.1)
    assert ew.amplitude_features(np.zeros((3, 178))).shape == (3, 6)


def test_report_and_alarms():
    y = np.array([0, 0, 0, 1, 1])
    p = np.array([0.1, 0.6, 0.2, 0.9, 0.4])
    r = ew.report(y, p)
    assert r["auc"] == roc_auc_score(y, p)
    assert (r["precision"], r["recall"]) == (0.5, 0.5)
    assert r["specificity"] == pytest.approx(2 / 3)
    assert ew.false_alarms_per_hour(y, p, 0.5) == pytest.approx(1200)


def test_bootstrap_diff_is_zero_for_same_model():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 200)
    p = rng.random(200)
    g = np.repeat(np.arange(40), 5)
    assert np.all(ew.bootstrap_auc_diff(y, p, p, g, n=50) == 0)
