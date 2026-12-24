"""Data, split and evaluation helpers for the 1-second EEG windows.

The course's dataset.csv is the UCI Epileptic Seizure Recognition data
without its first column. That column (e.g. "X21.V1.791") says which of
the 500 recordings a window came from and its position (1 to 23) in it.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, brier_score_loss, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold

DATA = Path(__file__).parent / "data" / "epileptic_seizure_windows.csv.gz"
FEATURES = [f"X{i}" for i in range(1, 179)]
SAMPLING_HZ = 4097 / 23.6  # Andrzejak et al. (2001): 4097 samples in 23.6 s
# UCI classes against the sets of the original paper. The UCI page calls
# classes 2 and 3 "tumor area" and "healthy area"; in the paper they are
# intracranial recordings of epilepsy patients between seizures.
CLASS_NAMES = {
    1: "crise",
    2: "zona epileptogênica, fora da crise",
    3: "hemisfério oposto, fora da crise",
    4: "voluntário, olhos fechados",
    5: "voluntário, olhos abertos",
}


def load(path: Path = DATA) -> pd.DataFrame:
    df = pd.read_csv(path)
    parts = df["window_id"].str.extract(r"^X(\d+)\.(.+)$")
    meta = pd.DataFrame({"window_id": df["window_id"], "recording": parts[1],
                         "position": parts[0].astype(int)})
    return pd.concat([meta, df[FEATURES + ["y"]], (df["y"] == 1).astype(int).rename("target")], axis=1)


def recording(df: pd.DataFrame, rec: str) -> np.ndarray:
    """The 23 windows of one recording glued back in order (4094 samples)."""
    part = df[df.recording == rec].sort_values("position")
    return part[FEATURES].to_numpy().ravel()


def split_by_recording(df: pd.DataFrame, seed: int = 0, valid: float = 0.15, test: float = 0.15):
    """Train/valid/test indices with every recording in a single part,
    stratified by the recording's class (1 to 5)."""
    rec = df.groupby("recording")["y"].first()
    rng = np.random.default_rng(seed)
    parts = {"train": [], "valid": [], "test": []}
    for _, recs in rec.groupby(rec):
        names = rng.permutation(recs.index.to_numpy())
        n_test, n_valid = round(len(names) * test), round(len(names) * valid)
        parts["test"] += list(names[:n_test])
        parts["valid"] += list(names[n_test:n_test + n_valid])
        parts["train"] += list(names[n_test + n_valid:])
    return tuple(np.flatnonzero(df.recording.isin(parts[k]).to_numpy()) for k in ("train", "valid", "test"))


def grouped_cv(n_splits: int = 5, seed: int = 0) -> StratifiedGroupKFold:
    return StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)


def amplitude_features(X: np.ndarray) -> np.ndarray:
    """Six summaries per window that do not depend on where the wave starts:
    standard deviation, line length, range, mean absolute value, standard
    deviation of the first difference and number of mean crossings."""
    X = np.asarray(X, dtype=float)
    d = np.diff(X, axis=1)
    centered = X - X.mean(axis=1, keepdims=True)
    crossings = (np.diff(np.sign(centered), axis=1) != 0).sum(axis=1)
    return np.column_stack([X.std(axis=1), np.abs(d).sum(axis=1), np.ptp(X, axis=1),
                            np.abs(X).mean(axis=1), d.std(axis=1), crossings])


AMPLITUDE_NAMES = ["desvio padrão", "comprimento da linha", "amplitude", "média absoluta",
                   "desvio da diferença", "cruzamentos da média"]


def report(y: np.ndarray, p: np.ndarray, thresh: float = 0.5) -> dict:
    """Same metrics as the course's report, plus average precision and Brier score."""
    y, p = np.asarray(y), np.asarray(p)
    pred = p > thresh
    return {
        "auc": roc_auc_score(y, p),
        "ap": average_precision_score(y, p),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred),
        "specificity": ((~pred) & (y == 0)).sum() / (y == 0).sum(),
        "brier": brier_score_loss(y, p),
    }


def false_alarms_per_hour(y: np.ndarray, p: np.ndarray, thresh: float) -> float:
    """False positive rate scaled to one window per second of monitoring."""
    neg = np.asarray(y) == 0
    return float((np.asarray(p)[neg] > thresh).mean() * 3600)


def recording_scores(df: pd.DataFrame, p: np.ndarray, idx: np.ndarray, thresh: float = 0.5) -> pd.DataFrame:
    """One row per recording: class, mean probability and windows above thresh."""
    part = df.iloc[idx][["recording", "y", "target"]].assign(p=p, hit=p > thresh)
    return part.groupby("recording").agg(y=("y", "first"), target=("target", "first"),
                                         p_mean=("p", "mean"), hits=("hit", "sum"))


def bootstrap_auc_diff(y, p_a, p_b, groups, n: int = 2000, seed: int = 0) -> np.ndarray:
    """AUC(a) - AUC(b) over bootstrap samples of whole recordings."""
    y, p_a, p_b, groups = map(np.asarray, (y, p_a, p_b, groups))
    uniq = np.unique(groups)
    pos = {g: np.flatnonzero(groups == g) for g in uniq}
    rng = np.random.default_rng(seed)
    out = np.empty(n)
    for i in range(n):
        idx = np.concatenate([pos[g] for g in rng.choice(uniq, len(uniq))])
        out[i] = roc_auc_score(y[idx], p_a[idx]) - roc_auc_score(y[idx], p_b[idx])
    return out
