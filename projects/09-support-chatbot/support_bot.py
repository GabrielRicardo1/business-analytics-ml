"""FAQ retrieval, related-question suggestions and hand-off to a human for the course's support chatbot."""
import html
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

DATA = Path(__file__).parent / "data"

# The prompt the course wraps around every user message before calling the chat engine.
COURSE_PROMPT = (
    "Você é um atendente de suporte especializado. O usuário fez a seguinte pergunta: '{q}'. "
    "Considere todos os documentos com perguntas e respostas disponíveis e forneça uma resposta "
    "detalhada e precisa, fazendo recomendações quando isso for pertinente. Seja pró-ativo."
)


def docx_paragraphs(path):
    """Text of each non-empty paragraph of a .docx, read straight from word/document.xml."""
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    out = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        text = html.unescape("".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", p))).strip()
        if text:
            out.append(text)
    return out


def load_faq(paths=None):
    """One row per question/answer pair, numbered from 1 in file order."""
    paths = paths or sorted(DATA.glob("FAQ*.docx"))
    rows = []
    for path in paths:
        current = None
        for line in docx_paragraphs(path):
            if line.startswith("Pergunta:"):
                current = {"source": Path(path).name, "question": line[9:].strip(), "answer": ""}
                rows.append(current)
            elif line.startswith("Resposta:") and current is not None:
                current["answer"] = line[9:].strip()
            elif current is not None and current["answer"]:
                current["answer"] += " " + line
    faq = pd.DataFrame(rows, columns=["source", "question", "answer"])
    faq.insert(0, "faq_id", range(1, len(faq) + 1))
    return faq


def load_questions(path=None):
    q = pd.read_csv(path or DATA / "eval_questions.csv", dtype={"faq_id": "Int64"})
    q["in_scope"] = q["faq_id"].notna()
    return q


def faq_texts(faq, fields="question"):
    if fields == "question":
        return faq["question"].tolist()
    if fields == "question+answer":
        return (faq["question"] + " " + faq["answer"]).tolist()
    raise ValueError(fields)


def _unit_rows(m):
    m = np.asarray(m, dtype=float)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


class TfidfRetriever:
    """Mean of word (1-2 gram) and character (3-5 gram) TF-IDF cosines, accents stripped."""

    name = "TF-IDF"

    def __init__(self):
        self.word = TfidfVectorizer(strip_accents="unicode", ngram_range=(1, 2), sublinear_tf=True)
        self.char = TfidfVectorizer(strip_accents="unicode", analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)

    def fit(self, docs):
        self.word.fit(docs)
        self.char.fit(docs)
        self._dw = self.word.transform(docs)
        self._dc = self.char.transform(docs)
        return self

    def scores(self, queries):
        w = (self.word.transform(queries) @ self._dw.T).toarray()
        c = (self.char.transform(queries) @ self._dc.T).toarray()
        return (w + c) / 2


class EmbeddingRetriever:
    """Cosine between sentence embeddings. `encode` maps a list of strings to a 2-D array."""

    def __init__(self, encode=None, model_name=None, query_prefix="", doc_prefix="", name=None):
        if encode is None:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(model_name)
            encode = lambda texts: model.encode(texts, normalize_embeddings=True)
        self.encode = encode
        self.query_prefix, self.doc_prefix = query_prefix, doc_prefix
        self.name = name or model_name or "embeddings"

    def fit(self, docs):
        self._docs = _unit_rows(self.encode([self.doc_prefix + d for d in docs]))
        return self

    def scores(self, queries):
        return _unit_rows(self.encode([self.query_prefix + q for q in queries])) @ self._docs.T


# Thresholds chosen in support_chatbot.ipynb (question+answer index, wrong answer weighted 2x a needless handoff).
# A suggestion must also sit within related_margin of the best score.
TFIDF_SETTINGS = {"fields": "question+answer", "threshold": 0.27, "related_threshold": 0.2, "related_margin": 0.05}
E5_SETTINGS = {"fields": "question+answer", "threshold": 0.887, "related_threshold": 0.87, "related_margin": 0.01}

THANKS = re.compile(r"\b(obrigad[oa]s?|valeu|agrade[cç]o|grat[oa])\b", re.I)
GREETING = re.compile(r"^\s*(oi|ol[aá]|bom dia|boa tarde|boa noite|e a[ií])\b", re.I)


@dataclass
class Reply:
    kind: str  # "answer", "handoff" or "smalltalk"
    text: str
    faq_id: int | None = None
    question: str | None = None  # the FAQ question that was matched
    score: float | None = None
    related: list = field(default_factory=list)  # (faq_id, question, score)


class SupportBot:
    """Answers from the closest FAQ entry, suggests the next closest ones and hands off below a threshold.

    `generate(message, entries)` can replace the fixed answer with text from an LLM; `entries` are the
    FAQ rows that passed the threshold, best first. Without it the bot quotes the FAQ answer.
    """

    def __init__(self, faq, retriever, fields="question+answer", threshold=0.27, related_threshold=0.2,
                 related_margin=0.05, max_related=2, generate=None):
        self.faq = faq.reset_index(drop=True)
        self.retriever = retriever.fit(faq_texts(self.faq, fields))
        self.threshold, self.related_threshold = threshold, related_threshold
        self.related_margin, self.max_related = related_margin, max_related
        self.generate = generate
        contact = self.faq[self.faq["question"].str.contains("contato", case=False)]
        self.contact = contact["answer"].iloc[0] if len(contact) else ""

    def smalltalk(self, message):
        if THANKS.search(message) and "?" not in message:
            return "Por nada! Se surgir outra dúvida, é só escrever."
        if GREETING.match(message) and len(message.split()) <= 4:
            return "Olá! Qual é a sua dúvida? Posso ajudar com pedidos, entregas, trocas, pagamentos e cadastro."
        return None

    def reply(self, message):
        message = message.strip()
        small = self.smalltalk(message)
        if small:
            return Reply("smalltalk", small)
        s = self.retriever.scores([message])[0]
        order = np.argsort(-s, kind="stable")
        best = int(order[0])
        floor = max(self.related_threshold, s[best] - self.related_margin)
        if s[best] < self.threshold:
            related = [self._entry(i, s) for i in order[: self.max_related] if s[i] >= floor]
            text = "Não encontrei essa informação nas nossas perguntas frequentes. " + self.contact
            return Reply("handoff", text.strip(), score=float(s[best]), related=related)
        related = [self._entry(i, s) for i in order[1:] if s[i] >= floor][: self.max_related]
        row = self.faq.iloc[best]
        text = row["answer"]
        if self.generate is not None:
            text = self.generate(message, [row.to_dict()] + [self.faq.iloc[r[0] - 1].to_dict() for r in related])
        return Reply("answer", text, faq_id=int(row["faq_id"]), question=row["question"], score=float(s[best]),
                     related=related)

    def _entry(self, i, s):
        row = self.faq.iloc[int(i)]
        return int(row["faq_id"]), row["question"], float(s[i])


def rank_table(scores, questions, faq):
    """Per query: best FAQ id, its score and the rank of the right answer (NaN when out of scope)."""
    scores = np.asarray(scores)
    order = np.argsort(-scores, axis=1, kind="stable")
    ids = faq["faq_id"].to_numpy()
    out = questions.copy()
    out["top_id"] = ids[order[:, 0]]
    out["top_score"] = scores[np.arange(len(scores)), order[:, 0]]
    ranks = []
    for row, target in zip(order, questions["faq_id"]):
        ranks.append(np.nan if pd.isna(target) else int(np.flatnonzero(ids[row] == target)[0]) + 1)
    out["rank"] = ranks
    out["correct"] = out["rank"] == 1
    return out


def rank_metrics(table):
    ins = table[table["in_scope"]]
    return {"top1": float((ins["rank"] == 1).mean()), "recall3": float((ins["rank"] <= 3).mean()),
            "mrr": float((1 / ins["rank"]).mean())}


def decisions(table, threshold):
    """Outcome of each query when the bot answers at or above `threshold`."""
    answered = table["top_score"] >= threshold
    return np.select(
        [answered & table["correct"], answered & ~table["correct"], ~answered & table["in_scope"]],
        ["right answer", "wrong answer", "needless handoff"],
        "right handoff",
    )


def outcome_counts(table, threshold):
    order = ["right answer", "wrong answer", "needless handoff", "right handoff"]
    return pd.Series(decisions(table, threshold)).value_counts().reindex(order, fill_value=0)


def best_threshold(table, grid=None, wrong_cost=2.0):
    """Threshold that minimises wrong answers (weighted) plus needless handoffs on `table`."""
    grid = np.append(np.unique(table["top_score"]), np.inf) if grid is None else np.asarray(grid)
    costs = []
    for t in grid:
        c = outcome_counts(table, t)
        costs.append(wrong_cost * c["wrong answer"] + c["needless handoff"])
    return float(grid[int(np.argmin(costs))])


def cross_validated_outcomes(table, folds=5, repeats=20, wrong_cost=2.0, seed=0):
    """Pick the threshold on k-1 folds, count outcomes on the held-out fold; returns mean shares."""
    rng = np.random.default_rng(seed)
    totals = pd.Series(0.0, index=["right answer", "wrong answer", "needless handoff", "right handoff"])
    for _ in range(repeats):
        fold = rng.permutation(np.arange(len(table)) % folds)
        for k in range(folds):
            t = best_threshold(table[fold != k], wrong_cost=wrong_cost)
            totals += outcome_counts(table[fold == k], t)
    return totals / totals.sum()
