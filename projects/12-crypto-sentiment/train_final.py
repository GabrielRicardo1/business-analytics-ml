"""Fine-tunes the chosen model on all 138 sentences and saves it to model/ for app.py.

The accuracy interval written to meta.json comes from the cross-validation in
data/predictions.csv (run_cv.py), not from this fit.
"""
import json
import warnings

import pandas as pd

import sentiment as s

CHOSEN = "finbert_ft"
CHECKPOINT = s.FINBERT_PT


def main():
    warnings.filterwarnings("ignore")
    df = s.load_headlines()
    model, tok = s.fine_tune(CHECKPOINT, df["text"].map(s.clean), df["label"], seed=42)
    model.save_pretrained(s.MODEL_DIR)
    tok.save_pretrained(s.MODEL_DIR)

    pred = pd.read_csv(s.DATA / "predictions.csv").query("model == @CHOSEN")
    hits = (pred["pred"] == pred["label"]).groupby(pred["row"]).mean()
    acc = hits.mean()
    lo, hi = s.wilson_interval(acc * len(hits), len(hits))
    meta = {"base": CHECKPOINT, "trained_on": len(df), "cv_accuracy": round(acc, 4),
            "accuracy_low": round(lo, 4), "accuracy_high": round(hi, 4)}
    (s.MODEL_DIR / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(meta)


if __name__ == "__main__":
    main()
