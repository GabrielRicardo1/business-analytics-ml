"""Interface strings for app.py, one dictionary per language."""

DEFAULT = "pt-BR"
LANGS = {"pt-BR": "PT-BR", "en": "EN"}

TEXT = {
    "pt-BR": {
        "title": "Sentimento de notícias sobre cripto",
        "intro": "Cole uma ou várias manchetes, uma por linha. O modelo classifica cada uma "
                 "como negativa, neutra ou positiva e resume o conjunto num índice de -1 a +1.",
        "input": "Manchetes",
        "placeholder": "Bitcoin atinge novo recorde histórico\nHackers roubam milhões de exchange",
        "run": "Classificar",
        "empty": "Digite ao menos uma manchete.",
        "index": "Índice de sentimento",
        "index_help": "Média de P(positiva) - P(negativa) das manchetes. Perto de 0 = neutro ou dividido.",
        "shares": "Distribuição das classes",
        "table": "Manchetes classificadas",
        "col_text": "Manchete",
        "col_label": "Classe",
        "col_score": "Índice",
        "col_conf": "Confiança",
        "labels": ["Negativa", "Neutra", "Positiva"],
        "n": "{n} manchetes",
        "model": "Modelo: {name}",
        "missing": "Modelo não encontrado em {path}. Rode `python train_final.py` uma vez para treinar e salvar.",
        "caveat": "Treinado em 138 frases curtas do curso; a acurácia estimada fica entre {lo} e {hi}. "
                  "Use como termômetro, não como sinal de compra ou venda.",
        "history": "Histórico da sessão",
    },
    "en": {
        "title": "Crypto news sentiment",
        "intro": "Paste one or more headlines, one per line. The model labels each as negative, "
                 "neutral or positive and sums the batch up in an index from -1 to +1.",
        "input": "Headlines",
        "placeholder": "Bitcoin atinge novo recorde histórico\nHackers roubam milhões de exchange",
        "run": "Classify",
        "empty": "Type at least one headline.",
        "index": "Sentiment index",
        "index_help": "Mean of P(positive) - P(negative) over the headlines. Near 0 = neutral or split.",
        "shares": "Class distribution",
        "table": "Classified headlines",
        "col_text": "Headline",
        "col_label": "Class",
        "col_score": "Index",
        "col_conf": "Confidence",
        "labels": ["Negative", "Neutral", "Positive"],
        "n": "{n} headlines",
        "model": "Model: {name}",
        "missing": "No model found at {path}. Run `python train_final.py` once to train and save it.",
        "caveat": "Trained on the course's 138 short Portuguese sentences; estimated accuracy is between "
                  "{lo} and {hi}. Treat it as a gauge, not as a buy or sell signal.",
        "history": "Session history",
    },
}


def fmt_pct(x):
    return f"{x * 100:.0f}%"


def fmt_num(x, lang, digits=2):
    s = f"{x:+.{digits}f}"
    return s.replace(".", ",") if lang == "pt-BR" else s
