"""Sentiment of crypto headlines: data, cleaning, evaluation and the models compared in the notebook.

torch and transformers are imported inside the functions that need them, so the
data and evaluation code runs without them.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import FeatureUnion, make_pipeline

HERE = Path(__file__).parent
DATA = HERE / "data"
MODEL_DIR = HERE / "model"  # written by train_final.py, read by app.py
LABELS = ["Negativo", "Neutro", "Positivo"]  # index = class id, same order as the course

# Hugging Face checkpoints used in the comparison
BERT_EN = "google-bert/bert-base-uncased"
BERTIMBAU = "neuralmind/bert-base-portuguese-cased"
FINBERT_PT = "lucas-leme/FinBERT-PT-BR"
XLMR_SENT = "cardiffnlp/twitter-xlm-roberta-base-sentiment"

# BERTimbau's main branch only has a pre-1.6 pickle, which current torch refuses to
# load safely; the Hugging Face conversion bot's safetensors copy is pinned instead.
REVISIONS = {BERTIMBAU: "4a78cfbf83c9c97533dd6d6694ca4323029ff061"}

# label names each zero-shot checkpoint uses, mapped to our class ids
ZERO_SHOT_LABELS = {
    FINBERT_PT: {"NEGATIVE": 0, "NEUTRAL": 1, "POSITIVE": 2},
    XLMR_SENT: {"negative": 0, "neutral": 1, "positive": 2},
}


def load_headlines(path=None):
    df = pd.read_csv(path or DATA / "headlines.csv")
    df = df.rename(columns={"ID": "id", "Data": "date", "texto": "text", "sentimento": "sentiment"})
    df["label"] = df["sentiment"].map({s: i for i, s in enumerate(LABELS)})
    return df[["id", "date", "text", "sentiment", "label"]]


def course_clean(text):
    """The course's cleaning: drops URLs, hashtags, mentions and every digit."""
    for pattern in (r"http\S+", r"#\w+", r"@\w+", r"\d+"):
        text = re.sub(pattern, "", text)
    return text


def clean(text):
    """Drops URLs and mentions, keeps the hashtag word and the numbers ("100 mil", "2.0")."""
    text = re.sub(r"http\S+|@\w+", "", text)
    text = re.sub(r"#(\w+)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_language(texts, candidates=None):
    """langid over each text; with candidates, langid only chooses among those languages."""
    import langid
    ident = langid.langid.LanguageIdentifier.from_modelstring(langid.langid.model, norm_probs=True)
    if candidates:
        ident.set_languages(list(candidates))
    return [ident.classify(t)[0] for t in texts]


def cv_folds(y, n_splits=5, n_repeats=3, seed=12):
    """Repeated stratified k-fold as a list of (repeat, fold, train_idx, test_idx)."""
    rskf = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=seed)
    return [(k // n_splits, k % n_splits, tr, te) for k, (tr, te) in enumerate(rskf.split(np.zeros(len(y)), y))]


def wilson_interval(k, n, alpha=0.05):
    z = stats.norm.ppf(1 - alpha / 2)
    p = k / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return centre - half, centre + half


def scores(y_true, y_pred):
    return {"accuracy": accuracy_score(y_true, y_pred),
            "macro_f1": f1_score(y_true, y_pred, average="macro", labels=[0, 1, 2], zero_division=0)}


def paired_bootstrap(correct_a, correct_b, n_boot=10_000, seed=0):
    """Accuracy difference A - B with a 95% interval, resampling sentences.

    correct_a and correct_b are (n_sentences, n_repeats) arrays of 0/1 hits, so a
    sentence keeps all of its repeats when it is drawn."""
    a, b = np.asarray(correct_a, float), np.asarray(correct_b, float)
    a, b = a.reshape(len(a), -1).mean(axis=1), b.reshape(len(b), -1).mean(axis=1)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), size=(n_boot, len(a)))
    diffs = a[idx].mean(axis=1) - b[idx].mean(axis=1)
    return a.mean() - b.mean(), np.quantile(diffs, [0.025, 0.975])


def majority_proba(train_y, n_test):
    p = np.bincount(train_y, minlength=3) / len(train_y)
    out = np.zeros((n_test, 3))
    out[:, p.argmax()] = 1.0
    return out


def tfidf_model(alpha=0.1):
    feats = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, lowercase=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
    ])
    return make_pipeline(feats, LogisticRegression(alpha=alpha, max_iter=2000))


def sentiment_score(proba):
    """P(positive) - P(negative), from -1 to +1; a confident neutral sits at 0."""
    proba = np.atleast_2d(proba)
    return proba[:, 2] - proba[:, 0]


def market_index(proba):
    """Aggregate of a batch of headlines: mean score and the share of each predicted class."""
    proba = np.atleast_2d(proba)
    pred = proba.argmax(axis=1)
    share = np.bincount(pred, minlength=3) / len(pred)
    return {"score": float(sentiment_score(proba).mean()),
            **{LABELS[i]: float(share[i]) for i in range(3)}, "n": int(len(pred))}


# --- transformers -----------------------------------------------------------

def set_seed(seed):
    import random

    import torch
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def fine_tune(checkpoint, texts, y, epochs=10, lr=2e-5, batch_size=8, grad_accum=2,
              weight_decay=0.01, max_length=64, seed=42):
    """Fine-tunes checkpoint with the course's recipe (Trainer defaults: AdamW, linear decay, no warmup).

    Returns (model, tokenizer). Written as a plain torch loop so it runs without
    accelerate/datasets and gives the same result for the same seed."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    set_seed(seed)
    rev = REVISIONS.get(checkpoint)
    tok = AutoTokenizer.from_pretrained(checkpoint, revision=rev)
    model = AutoModelForSequenceClassification.from_pretrained(
        checkpoint, revision=rev, num_labels=3, id2label=dict(enumerate(LABELS)),
        label2id={s: i for i, s in enumerate(LABELS)}, ignore_mismatched_sizes=True,
        problem_type="single_label_classification")
    if checkpoint in ZERO_SHOT_LABELS:
        _reorder_head(model, checkpoint)
    enc = tok(list(texts), padding=True, truncation=True, max_length=max_length, return_tensors="pt")
    y = torch.as_tensor(np.asarray(y), dtype=torch.long)
    n = len(y)
    steps = epochs * int(np.ceil(np.ceil(n / batch_size) / grad_accum))
    no_decay = ("bias", "LayerNorm.weight")
    groups = [
        {"params": [p for name, p in model.named_parameters() if not name.endswith(no_decay)], "weight_decay": weight_decay},
        {"params": [p for name, p in model.named_parameters() if name.endswith(no_decay)], "weight_decay": 0.0},
    ]
    opt = torch.optim.AdamW(groups, lr=lr)
    sched = get_linear_schedule_with_warmup(opt, 0, steps)
    gen = torch.Generator().manual_seed(seed)
    model.train()
    for _ in range(epochs):
        order = torch.randperm(n, generator=gen)
        batches = [order[i:i + batch_size] for i in range(0, n, batch_size)]
        for b, idx in enumerate(batches):
            out = model(**{k: v[idx] for k, v in enc.items()}, labels=y[idx])
            (out.loss / grad_accum).backward()
            if (b + 1) % grad_accum == 0 or b + 1 == len(batches):
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                opt.zero_grad()
    model.eval()
    return model, tok


def _reorder_head(model, checkpoint):
    """Starts from a sentiment model's own classifier, with its rows moved to our class order."""
    import torch
    from transformers import AutoConfig
    names = AutoConfig.from_pretrained(checkpoint).id2label
    order = [0] * 3
    for j in range(3):
        order[ZERO_SHOT_LABELS[checkpoint][names[j]]] = j
    head = model.classifier
    with torch.no_grad():
        head.weight.copy_(head.weight[order].clone())
        head.bias.copy_(head.bias[order].clone())


def predict_proba(model, tok, texts, max_length=64, batch_size=32):
    import torch
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), batch_size):
            enc = tok(list(texts[i:i + batch_size]), padding=True, truncation=True,
                      max_length=max_length, return_tensors="pt")
            out.append(torch.softmax(model(**enc).logits, dim=-1).numpy())
    return np.vstack(out)


def load_zero_shot(checkpoint):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(checkpoint)
    model = AutoModelForSequenceClassification.from_pretrained(checkpoint).eval()
    return model, tok


def zero_shot_proba(model, tok, texts, checkpoint):
    """Probabilities from an off-the-shelf sentiment model, reordered to our class ids.

    FinBERT-PT-BR's config declares multi-label, but it was trained with one label
    per text, so softmax is applied to its logits like the others."""
    raw = predict_proba(model, tok, texts, max_length=128)
    names = model.config.id2label
    order = np.empty(3, dtype=int)
    for j in range(3):
        order[ZERO_SHOT_LABELS[checkpoint][names[j]]] = j
    return raw[:, order]
