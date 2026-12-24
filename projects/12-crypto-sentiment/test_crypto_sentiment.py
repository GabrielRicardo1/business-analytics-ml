import re

import numpy as np
import pytest

import sentiment as s


@pytest.fixture(scope="module")
def df():
    return s.load_headlines()


def test_dataset_shape_and_classes(df):
    assert len(df) == 138
    assert df["sentiment"].value_counts().to_dict() == {"Positivo": 50, "Negativo": 48, "Neutro": 40}
    assert df["label"].notna().all()
    assert df["date"].nunique() == 1  # every row has the same date


def test_labels_follow_course_mapping(df):
    assert dict(zip(df["sentiment"], df["label"])) == {"Negativo": 0, "Neutro": 1, "Positivo": 2}


def test_course_clean_drops_numbers():
    assert s.course_clean("Bitcoin pode chegar a 100 mil dólares") == "Bitcoin pode chegar a  mil dólares"
    assert s.course_clean("Ethereum 2.0 promete") == "Ethereum . promete"


def test_clean_keeps_numbers_and_hashtag_words():
    assert s.clean("Bitcoin atinge recorde! #Bitcoin #Cripto") == "Bitcoin atinge recorde! Bitcoin Cripto"
    assert s.clean("Ethereum 2.0 via @dev http://x.io/a") == "Ethereum 2.0 via"


def test_language_filter_drops_portuguese_rows(df):
    pytest.importorskip("langid")
    free = np.array(s.detect_language(df["text"]))
    assert (free != "pt").sum() == 9
    restricted = np.array(s.detect_language(df["text"], candidates=["pt", "en", "es"]))
    assert (restricted == "pt").sum() >= 137


def test_cv_folds_cover_every_row_once_per_repeat(df):
    y = df["label"].to_numpy()
    folds = s.cv_folds(y, n_splits=5, n_repeats=3)
    assert len(folds) == 15
    for r in range(3):
        test_idx = np.concatenate([te for rep, _, _, te in folds if rep == r])
        assert np.array_equal(np.sort(test_idx), np.arange(len(y)))
    for _, _, tr, te in folds:
        assert not set(tr) & set(te)
        assert np.bincount(y[te], minlength=3).min() >= 7  # stratified: 8 to 10 per class


def test_wilson_interval_width_at_138():
    lo, hi = s.wilson_interval(110, 138)
    assert lo < 110 / 138 < hi
    assert 0.13 < hi - lo < 0.15


def test_scores_and_macro_f1():
    y = np.array([0, 0, 1, 1, 2, 2])
    out = s.scores(y, np.array([0, 0, 1, 2, 2, 2]))
    assert out["accuracy"] == pytest.approx(5 / 6)
    assert 0 < out["macro_f1"] < 1
    assert s.scores(y, np.zeros(6, int))["macro_f1"] == pytest.approx(0.5 / 3)  # class 0: precision 1/3, recall 1


def test_paired_bootstrap_identical_models():
    hits = np.random.default_rng(1).integers(0, 2, size=(50, 3))
    diff, (lo, hi) = s.paired_bootstrap(hits, hits)
    assert diff == 0 and lo == 0 and hi == 0


def test_paired_bootstrap_sign():
    a = np.ones((40, 3))
    b = np.zeros((40, 3))
    diff, (lo, hi) = s.paired_bootstrap(a, b)
    assert diff == 1 and lo == 1


def test_majority_baseline():
    p = s.majority_proba(np.array([2, 2, 0, 1]), 3)
    assert (p.argmax(axis=1) == 2).all()


def test_tfidf_model_learns_training_set(df):
    m = s.tfidf_model().fit(df["text"], df["label"])
    assert (m.predict(df["text"]) == df["label"]).mean() > 0.95


def test_sentiment_score_and_index():
    proba = np.array([[0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.0, 0.1, 0.9]])
    assert np.allclose(s.sentiment_score(proba), [-0.7, 0.0, 0.9])
    idx = s.market_index(proba)
    assert idx["n"] == 3
    assert idx["score"] == pytest.approx(0.2 / 3)
    assert idx["Negativo"] == idx["Neutro"] == idx["Positivo"] == pytest.approx(1 / 3)


def test_zero_shot_reorders_labels():
    """FinBERT-PT-BR outputs POSITIVE, NEGATIVE, NEUTRAL; the reorder must give our Negativo, Neutro, Positivo."""
    names = {0: "POSITIVE", 1: "NEGATIVE", 2: "NEUTRAL"}
    order = np.empty(3, dtype=int)
    for j in range(3):
        order[s.ZERO_SHOT_LABELS[s.FINBERT_PT][names[j]]] = j
    raw = np.array([[0.7, 0.2, 0.1]])  # positive in the model's order
    assert raw[:, order].argmax() == 2


def test_fine_tune_smoke():
    """Two steps on a tiny random BERT, only to check the loop and the shapes."""
    pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    import tempfile

    from transformers import BertConfig, BertForSequenceClassification, BertTokenizerFast
    with tempfile.TemporaryDirectory() as d:
        vocab = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "bitcoin", "sobe", "cai", "mercado"]
        (open(f"{d}/vocab.txt", "w").write("\n".join(vocab)))
        BertTokenizerFast(f"{d}/vocab.txt").save_pretrained(d)
        cfg = BertConfig(vocab_size=len(vocab), hidden_size=16, num_hidden_layers=1,
                         num_attention_heads=2, intermediate_size=32, num_labels=3)
        BertForSequenceClassification(cfg).save_pretrained(d)
        model, tok = s.fine_tune(d, ["bitcoin sobe", "bitcoin cai", "mercado"], [2, 0, 1], epochs=1, batch_size=2)
        p = s.predict_proba(model, tok, ["bitcoin sobe", "mercado cai"])
    assert p.shape == (2, 3)
    assert np.allclose(p.sum(axis=1), 1)


def test_reorder_head_keeps_predictions(tmp_path, monkeypatch):
    """A tiny model with FinBERT-PT-BR's label order: after the reorder, column k must be our class k."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from transformers import BertConfig, BertForSequenceClassification
    cfg = BertConfig(vocab_size=20, hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
                     intermediate_size=32, num_labels=3,
                     id2label={0: "POSITIVE", 1: "NEGATIVE", 2: "NEUTRAL"})
    torch.manual_seed(0)
    BertForSequenceClassification(cfg).save_pretrained(tmp_path)
    monkeypatch.setitem(s.ZERO_SHOT_LABELS, str(tmp_path), s.ZERO_SHOT_LABELS[s.FINBERT_PT])
    original = BertForSequenceClassification.from_pretrained(tmp_path).eval()
    moved = BertForSequenceClassification.from_pretrained(tmp_path).eval()
    s._reorder_head(moved, str(tmp_path))
    ids = torch.tensor([[2, 5, 7, 3]])
    with torch.no_grad():
        a, b = original(input_ids=ids).logits[0], moved(input_ids=ids).logits[0]
    assert torch.allclose(b, a[[1, 2, 0]])  # Negativo <- NEGATIVE, Neutro <- NEUTRAL, Positivo <- POSITIVE


def test_app_text_parity():
    from app_text import DEFAULT, LANGS, TEXT, fmt_num
    assert DEFAULT == "pt-BR" and set(TEXT) == set(LANGS)
    keys = set(TEXT["pt-BR"])
    for lang, strings in TEXT.items():
        assert set(strings) == keys, lang
        assert len(strings["labels"]) == 3
        for k, v in strings.items():
            # placeholders must match across languages
            assert sorted(re.findall(r"{(\w+)}", str(v))) == sorted(re.findall(r"{(\w+)}", str(TEXT["pt-BR"][k]))), (lang, k)
    assert fmt_num(0.25, "pt-BR") == "+0,25" and fmt_num(-0.25, "en") == "-0.25"
