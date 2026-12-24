"""Support chatbot over the course FAQ. Run with: streamlit run app.py"""
import streamlit as st

import support_bot as sb

st.set_page_config(page_title="Suporte", layout="centered")

RETRIEVERS = {
    "TF-IDF (sem modelo)": lambda: sb.TfidfRetriever(),
    "Embeddings multilíngues (e5-small)": lambda: sb.EmbeddingRetriever(
        model_name="intfloat/multilingual-e5-small", query_prefix="query: ", doc_prefix="query: "),
}
DEFAULTS = {"TF-IDF (sem modelo)": sb.TFIDF_SETTINGS, "Embeddings multilíngues (e5-small)": sb.E5_SETTINGS}


@st.cache_resource
def build_bot(choice):
    return sb.SupportBot(sb.load_faq(), RETRIEVERS[choice](), **DEFAULTS[choice])


with st.sidebar:
    choice = st.radio("Busca", list(RETRIEVERS))
    show_scores = st.checkbox("Mostrar similaridade", value=False)
    st.caption("As respostas vêm das 20 perguntas frequentes da loja. Abaixo do limiar de similaridade, "
               "o bot passa o contato do atendimento em vez de arriscar uma resposta.")
    if st.button("Limpar conversa"):
        st.session_state.messages = []

bot = build_bot(choice)
st.title("Atendimento")

if "messages" not in st.session_state:
    st.session_state.messages = []


def render(reply):
    if reply.question:
        st.caption(f"Com base na pergunta frequente: {reply.question}")
    st.write(reply.text)
    if show_scores and reply.score is not None:
        label = f"FAQ {reply.faq_id}" if reply.faq_id else "nenhuma resposta acima do limiar"
        st.caption(f"{label} · similaridade {reply.score:.2f} · limiar {bot.threshold:.2f}")
    if reply.related:
        st.caption("Você quis dizer:" if reply.kind == "handoff" else "Talvez também ajude:")
        for faq_id, question, score in reply.related:
            text = f"{question} ({score:.2f})" if show_scores else question
            st.button(text, key=f"rel-{len(st.session_state.messages)}-{faq_id}",
                      on_click=lambda q=question: st.session_state.update(pending=q))


for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        if m["role"] == "user":
            st.write(m["content"])
        else:
            if m["content"].question:
                st.caption(f"Com base na pergunta frequente: {m['content'].question}")
            st.write(m["content"].text)

prompt = st.chat_input("Escreva sua dúvida") or st.session_state.pop("pending", None)
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.write(prompt)
    reply = bot.reply(prompt)
    st.session_state.messages.append({"role": "assistant", "content": reply})
    with st.chat_message("assistant"):
        render(reply)
