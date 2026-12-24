"""Streamlit app for the fine-tuned model in model/.

    python train_final.py      # once, about 5 minutes on CPU
    streamlit run app.py
"""
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import sentiment as s
from app_text import DEFAULT, LANGS, TEXT, fmt_num, fmt_pct

MODEL_DIR = s.MODEL_DIR
COLORS = ["#ec4647", "#888888", "#257de0"]  # negative, neutral, positive
INK, MUTED = "#191919", "#666666"

st.set_page_config(page_title="Crypto sentiment", layout="centered")

# language: PT-BR unless the URL says otherwise, kept in ?lang= so a reload keeps it
if "lang" not in st.session_state:
    st.session_state.lang = st.query_params.get("lang") if st.query_params.get("lang") in LANGS else DEFAULT
    st.session_state.lang_switch = st.session_state.lang


def _switch_lang():
    # clicking the selected option clears a segmented control; keep the language instead
    if st.session_state.lang_switch is None:
        st.session_state.lang_switch = st.session_state.lang
    st.session_state.lang = st.session_state.lang_switch
    st.query_params["lang"] = st.session_state.lang


head, switch = st.columns([5, 1.4])
with switch:
    st.segmented_control("lang", list(LANGS), format_func=LANGS.get, key="lang_switch",
                         on_change=_switch_lang, label_visibility="collapsed")
lang = st.session_state.lang
T = TEXT[lang]
head.title(T["title"])


@st.cache_resource
def load_model():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    meta = json.loads((MODEL_DIR / "meta.json").read_text(encoding="utf-8"))
    tok = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR).eval()
    return model, tok, meta


if not (MODEL_DIR / "meta.json").exists():
    st.error(T["missing"].format(path=MODEL_DIR))
    st.stop()
model, tok, meta = load_model()

st.write(T["intro"])
st.caption(T["caveat"].format(lo=fmt_pct(meta["accuracy_low"]), hi=fmt_pct(meta["accuracy_high"])))

raw = st.text_area(T["input"], placeholder=T["placeholder"], height=150)
if st.button(T["run"], type="primary"):
    lines = [s.clean(x) for x in raw.splitlines() if x.strip()]
    if not lines:
        st.warning(T["empty"])
    else:
        proba = s.predict_proba(model, tok, lines)
        st.session_state.last = (lines, proba)
        st.session_state.setdefault("history", []).extend(zip(lines, proba))

if "last" in st.session_state:
    lines, proba = st.session_state.last
    idx = s.market_index(proba)

    gauge = go.Figure(go.Indicator(
        mode="gauge+number", value=idx["score"],
        number={"valueformat": "+.2f", "font": {"size": 44, "color": INK}},
        gauge={"axis": {"range": [-1, 1], "tickvals": [-1, -0.5, 0, 0.5, 1], "tickcolor": MUTED,
                        "tickfont": {"color": MUTED}},
               # a marker at the value instead of a bar filled from -1
               "bar": {"color": "rgba(0,0,0,0)"},
               "threshold": {"line": {"color": INK, "width": 5}, "thickness": 0.9, "value": idx["score"]},
               "steps": [{"range": [-1, -0.2], "color": "#fbdada"},
                         {"range": [-0.2, 0.2], "color": "#efefef"},
                         {"range": [0.2, 1], "color": "#cce3fd"}]}))
    gauge.update_layout(height=280, margin=dict(t=30, b=20, l=40, r=40),
                        separators=",." if lang == "pt-BR" else ".,")
    st.subheader(T["index"])
    st.caption(T["index_help"] + "  " + T["n"].format(n=idx["n"]))
    st.plotly_chart(gauge, width="stretch")

    shares = [idx[label] for label in s.LABELS]
    bar = go.Figure(go.Bar(x=shares, y=T["labels"], orientation="h", marker_color=COLORS,
                           text=[fmt_pct(v) for v in shares], textposition="outside",
                           textfont={"color": INK}, cliponaxis=False))
    bar.update_layout(height=180, margin=dict(t=10, b=10, l=10, r=40),
                      xaxis=dict(range=[0, 1.1], visible=False), yaxis=dict(autorange="reversed", tickfont={"color": INK}))
    st.subheader(T["shares"])
    st.plotly_chart(bar, width="stretch")

    def table(pairs):
        texts = [t for t, _ in pairs]
        p = np.array([q for _, q in pairs])
        return pd.DataFrame({
            T["col_text"]: texts,
            T["col_label"]: [T["labels"][i] for i in p.argmax(axis=1)],
            T["col_score"]: [fmt_num(v, lang) for v in s.sentiment_score(p)],
            T["col_conf"]: [fmt_pct(v) for v in p.max(axis=1)],
        })

    st.subheader(T["table"])
    st.dataframe(table(list(zip(lines, proba))), hide_index=True, width="stretch")
    if len(st.session_state.history) > len(lines):
        with st.expander(T["history"]):
            st.dataframe(table(st.session_state.history[::-1]), hide_index=True, width="stretch")

st.caption(T["model"].format(name=meta["base"]))
