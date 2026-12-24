import numpy as np
import pandas as pd
import pytest

import support_bot as sb


@pytest.fixture(scope="module")
def faq():
    return sb.load_faq()


@pytest.fixture(scope="module")
def bot(faq):
    return sb.SupportBot(faq, sb.TfidfRetriever())


def test_faq_has_the_twenty_pairs_of_the_two_files(faq):
    assert len(faq) == 20
    assert faq["source"].value_counts().to_dict() == {"FAQ1.docx": 10, "FAQ2.docx": 10}
    assert faq["faq_id"].tolist() == list(range(1, 21))
    assert (faq["answer"].str.len() > 20).all()
    assert faq.loc[3, "question"] == "A empresa oferece frete grátis?"
    assert "R$200" in faq.loc[3, "answer"]


def test_eval_questions_point_to_existing_faq_ids(faq):
    q = sb.load_questions()
    assert q["in_scope"].sum() == 60
    assert q.loc[q["in_scope"], "faq_id"].value_counts().eq(3).all()
    assert set(q.loc[q["in_scope"], "faq_id"]) == set(faq["faq_id"])
    assert set(q.loc[~q["in_scope"], "kind"]) == {"near_miss", "unrelated"}


def test_course_examples_get_the_matching_answer(bot):
    examples = {
        "Desejo comprar um produto. A empresa oferece frete grátis?": 4,
        "Como posso entrar em contato com o atendimento ao cliente?": 6,
        "A empresa oferece programa de fidelidade? Como faço para me cadastrar?": 10,
        "Posso reservar um produto online e retirar na loja?": 15,
    }
    for message, faq_id in examples.items():
        r = bot.reply(message)
        assert (r.kind, r.faq_id) == ("answer", faq_id), message
        assert r.question == bot.faq.loc[faq_id - 1, "question"]


def test_thanks_and_greetings_are_small_talk(bot):
    thanks = ("Muito obrigado. Você é um Chatbot muito inteligente e a Data Science Academy sempre "
              "surpreende com cursos e projetos incríveis.")
    assert bot.reply(thanks).kind == "smalltalk"
    assert bot.reply("Bom dia!").kind == "smalltalk"
    # a greeting or a thank-you with a real question goes to the FAQ search
    for message in ["Bom dia, posso pagar com Pix?", "Obrigado, e vocês aceitam boleto?"]:
        r = bot.reply(message)
        assert r.kind != "smalltalk" and r.score is not None


def test_suggestions_stay_close_to_the_best_score(faq):
    bot = sb.SupportBot(faq, sb.TfidfRetriever(), threshold=0.0, related_threshold=0.0, related_margin=0.05,
                        max_related=5)
    for message in ["Posso pagar com Pix?", "Quero rastrear minha encomenda", "Vocês entregam no exterior?"]:
        r = bot.reply(message)
        assert all(r.score - score <= 0.05 for _, _, score in r.related)


def test_handoff_suggests_the_closest_entry(faq):
    bot = sb.SupportBot(faq, sb.TfidfRetriever(), threshold=0.9, related_threshold=0.1)
    r = bot.reply("Vocês aceitam Pix?")
    assert r.kind == "handoff"
    assert r.related[0][0] == 5


def test_unrelated_question_is_handed_off_with_contact(bot):
    r = bot.reply("Quem ganhou o jogo ontem?")
    assert r.kind == "handoff"
    assert r.faq_id is None
    assert "atendimento@loja.com" in r.text


def test_related_questions_exclude_the_answer_and_respect_limits(faq):
    bot = sb.SupportBot(faq, sb.TfidfRetriever(), threshold=0.0, related_threshold=0.0, related_margin=1.0,
                        max_related=3)
    r = bot.reply("Posso trocar ou devolver um produto com defeito?")
    assert r.kind == "answer"
    ids = [x[0] for x in r.related]
    assert len(ids) == 3 and r.faq_id not in ids
    scores = [r.score] + [x[2] for x in r.related]
    assert scores == sorted(scores, reverse=True)


def test_generate_receives_the_retrieved_entries(faq):
    seen = {}

    def fake_llm(message, entries):
        seen["message"], seen["ids"] = message, [e["faq_id"] for e in entries]
        return "texto gerado"

    bot = sb.SupportBot(faq, sb.TfidfRetriever(), threshold=0.1, related_threshold=0.0, related_margin=1.0,
                        generate=fake_llm)
    r = bot.reply("Vocês aceitam Pix?")
    assert r.text == "texto gerado"
    assert seen["message"] == "Vocês aceitam Pix?"
    assert seen["ids"][0] == r.faq_id == 5
    assert seen["ids"][1:] == [x[0] for x in r.related]


def test_embedding_retriever_with_a_stub_encoder():
    vocab = ["frete", "senha", "pix"]

    def encode(texts):
        return np.array([[t.lower().count(w) for w in vocab] for t in texts], dtype=float)

    r = sb.EmbeddingRetriever(encode=encode, query_prefix="q ", doc_prefix="d ").fit(["frete grátis", "alterar senha", "pagar com pix"])
    s = r.scores(["qual o frete?", "esqueci a senha", "nada a ver"])
    assert s.shape == (3, 3)
    assert s[0].argmax() == 0 and s[1].argmax() == 1
    assert np.allclose(s[2], 0)
    assert np.isclose(s[0, 0], 1.0)


def test_tfidf_ignores_accents():
    r = sb.TfidfRetriever().fit(["Qual o horário da loja?", "Como trocar a senha?"])
    s = r.scores(["horario loja"])[0]
    assert s[0] > s[1]
    assert np.isclose(s[0], r.scores(["horário loja"])[0][0])


def _table():
    q = pd.DataFrame({
        "query": list("abcdef"),
        "faq_id": pd.array([1, 2, 3, None, None, 1], dtype="Int64"),
    })
    q["in_scope"] = q["faq_id"].notna()
    faq = pd.DataFrame({"faq_id": [1, 2, 3]})
    scores = np.array([
        [0.9, 0.1, 0.0],  # right, confident
        [0.2, 0.7, 0.1],  # right
        [0.5, 0.1, 0.3],  # wrong top (3 is second)
        [0.3, 0.2, 0.1],  # out of scope, low
        [0.1, 0.6, 0.0],  # out of scope, high
        [0.1, 0.2, 0.4],  # wrong, right answer last
    ])
    return sb.rank_table(scores, q, faq)


def test_rank_table_and_metrics():
    t = _table()
    assert t["top_id"].tolist() == [1, 2, 1, 1, 2, 3]
    assert t.loc[t["in_scope"], "rank"].tolist() == [1, 1, 2, 3]
    assert t.loc[~t["in_scope"], "rank"].isna().all()
    m = sb.rank_metrics(t)
    assert m["top1"] == 0.5 and m["recall3"] == 1.0
    assert np.isclose(m["mrr"], (1 + 1 + 0.5 + 1 / 3) / 4)


def test_outcomes_at_a_threshold():
    c = sb.outcome_counts(_table(), 0.45)
    assert c.to_dict() == {"right answer": 2, "wrong answer": 2, "needless handoff": 1, "right handoff": 1}
    c = sb.outcome_counts(_table(), 0.65)
    assert c.to_dict() == {"right answer": 2, "wrong answer": 0, "needless handoff": 2, "right handoff": 2}


def test_best_threshold_can_refuse_everything_when_answers_are_bad():
    t = _table()
    assert sb.best_threshold(t) == 0.7
    t["correct"] = False
    assert sb.best_threshold(t) == np.inf


def test_cross_validated_shares_sum_to_one():
    shares = sb.cross_validated_outcomes(_table(), folds=3, repeats=2)
    assert np.isclose(shares.sum(), 1.0)
    assert (shares >= 0).all()


def test_course_prompt_keeps_the_question():
    assert "'Tem frete?'" in sb.COURSE_PROMPT.format(q="Tem frete?")
