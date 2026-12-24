"""Out-of-fold predictions for every model, saved to data/predictions.csv.

Fine-tuning on CPU takes minutes per fold, so each fold is cached in
data/cv_cache/ and a rerun only trains what is missing.

    python run_cv.py                      # everything, 5 folds x 3 repeats
    python run_cv.py --repeats 1 --models bertimbau
"""
import argparse
import time
import warnings

import numpy as np
import pandas as pd

import sentiment as s

FINE_TUNED = {"bert_en": s.BERT_EN, "bertimbau": s.BERTIMBAU, "finbert_ft": s.FINBERT_PT}
ZERO_SHOT = {"finbert_pt": s.FINBERT_PT, "xlmr_sent": s.XLMR_SENT}
CACHE = s.DATA / "cv_cache"


def run(models, repeats):
    warnings.filterwarnings("ignore")
    CACHE.mkdir(exist_ok=True)
    df = s.load_headlines()
    X = df["text"].map(s.clean).to_numpy()
    X_course = df["text"].map(s.course_clean).to_numpy()
    y = df["label"].to_numpy()
    folds = [f for f in s.cv_folds(y, n_repeats=3) if f[0] < repeats]
    rows = []

    def keep(model, rep, fold, te, proba):
        for i, p in zip(te, proba):
            rows.append({"model": model, "repeat": rep, "fold": fold, "row": i,
                         "p_neg": p[0], "p_neu": p[1], "p_pos": p[2]})

    for rep, fold, tr, te in folds:
        if "majority" in models:
            keep("majority", rep, fold, te, s.majority_proba(y[tr], len(te)))
        if "tfidf" in models:
            keep("tfidf", rep, fold, te, s.tfidf_model().fit(X[tr], y[tr]).predict_proba(X[te]))

    for name, ck in ZERO_SHOT.items():
        if name not in models:
            continue
        path = CACHE / f"{name}.npy"
        if not path.exists():
            model, tok = s.load_zero_shot(ck)
            np.save(path, s.zero_shot_proba(model, tok, X, ck))
        proba = np.load(path)
        # no training, so every repeat sees the same prediction
        for rep, fold, _, te in folds:
            keep(name, rep, fold, te, proba[te])

    for name, ck in FINE_TUNED.items():
        if name not in models:
            continue
        # the course's model is trained on the course's cleaning (digits removed)
        texts = X_course if name == "bert_en" else X
        for rep, fold, tr, te in folds:
            path = CACHE / f"{name}_r{rep}_f{fold}.npy"
            if not path.exists():
                t0 = time.time()
                model, tok = s.fine_tune(ck, texts[tr], y[tr], seed=42 + 10 * rep + fold)
                np.save(path, s.predict_proba(model, tok, texts[te]))
                print(f"{name} repeat {rep} fold {fold}: {time.time() - t0:.0f}s", flush=True)
            keep(name, rep, fold, te, np.load(path))

    out = pd.DataFrame(rows)
    out["label"] = y[out["row"]]
    out["pred"] = out[["p_neg", "p_neu", "p_pos"]].to_numpy().argmax(axis=1)
    out.to_csv(s.DATA / "predictions.csv", index=False, float_format="%.5f")
    return out


def run_probes():
    """Every model, trained on all 138 sentences, on the 14 probe sentences in data/probes.csv."""
    warnings.filterwarnings("ignore")
    df = s.load_headlines()
    y = df["label"].to_numpy()
    probes = pd.read_csv(s.DATA / "probes.csv")
    P = probes["text"].map(s.clean).to_numpy()
    out = {"tfidf": s.tfidf_model().fit(df["text"].map(s.clean), y).predict_proba(P)}
    for name, ck in ZERO_SHOT.items():
        model, tok = s.load_zero_shot(ck)
        out[name] = s.zero_shot_proba(model, tok, P, ck)
    for name, ck in FINE_TUNED.items():
        path = CACHE / f"{name}_probes.npy"
        if name == "bertimbau" and (s.MODEL_DIR / "meta.json").exists():
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            model = AutoModelForSequenceClassification.from_pretrained(s.MODEL_DIR).eval()
            tok = AutoTokenizer.from_pretrained(s.MODEL_DIR)
            np.save(path, s.predict_proba(model, tok, P))
        if not path.exists():
            clean = s.course_clean if name == "bert_en" else s.clean
            model, tok = s.fine_tune(ck, df["text"].map(clean).to_numpy(), y, seed=42)
            np.save(path, s.predict_proba(model, tok, probes["text"].map(clean).to_numpy()))
        out[name] = np.load(path)
    rows = [{"model": m, "probe": pr, "p_neg": p[0], "p_neu": p[1], "p_pos": p[2]}
            for m, proba in out.items() for pr, p in zip(probes["probe"], proba)]
    res = pd.DataFrame(rows).merge(probes, on="probe")
    res["pred"] = res[["p_neg", "p_neu", "p_pos"]].to_numpy().argmax(axis=1)
    res.to_csv(s.DATA / "probe_predictions.csv", index=False, float_format="%.5f")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--models", nargs="+",
                    default=["majority", "tfidf", *ZERO_SHOT, *FINE_TUNED])
    ap.add_argument("--probes", action="store_true", help="only the probe sentences")
    a = ap.parse_args()
    if a.probes:
        res = run_probes()
        lab = res["sentiment"].map({v: i for i, v in enumerate(s.LABELS)})
        print(res.assign(hit=res["pred"] == lab).groupby("model")["hit"].sum())
    else:
        res = run(a.models, a.repeats)
        print(res.assign(hit=res["pred"] == res["label"]).groupby("model")["hit"].mean().round(3))
