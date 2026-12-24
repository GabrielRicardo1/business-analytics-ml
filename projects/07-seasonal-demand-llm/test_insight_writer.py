import datetime as dt
import io
import json

import pandas as pd
import pytest

import insight_writer as iw
import seasonal_demand as sd


@pytest.fixture(scope="module")
def con():
    c = sd.connect()
    yield c
    c.close()


@pytest.fixture(scope="module")
def facts(con):
    return sd.product_facts(con)


def test_template_notes_use_only_the_facts(con, facts):
    notes = iw.write_notes(con, facts, iw.TemplateWriter())
    assert len(notes) == 20
    assert (notes["unsupported"] == "").all()
    assert "$" not in "".join(notes["note"].str.replace("R$", "", regex=False))


def test_check_flags_invented_numbers_and_dates():
    f = {"units": 3, "rate": 0.0588, "cover": 1530.0, "start": dt.date(2024, 5, 5)}
    text = "Vendeu 3 unidades, 0,06 por dia, cobertura de 1.530 dias, temporada a partir de 05/05/2024."
    assert iw.unsupported(text, f) == []
    bad = "Margem de erro de 5%, pico em 12/05/2024, média de 2.25 por mês."
    assert iw.unsupported(bad, f) == ["5", "2.25", "12/05/2024"]


def test_list_markers_and_names_are_not_claims():
    f = {"product": 'TV 55"', "stock": 20}
    text = '1. A TV 55" tem 20 unidades.\n2. Monitorar vendas.'
    assert iw.unsupported(text, f) == []


def test_messages_carry_every_fact_without_currency(con, facts):
    row = next(facts.itertuples())
    f = iw.build_facts(row)
    system, user = iw.build_messages(f)
    assert "não dinheiro" in system["content"]
    assert "$" not in user["content"]
    for key in ("units_sold", "net_stock", "cover_days", "window_days"):
        assert f"{key}: " in user["content"]


def test_ollama_writer_posts_the_messages(monkeypatch, facts):
    sent = {}

    def fake_urlopen(req, timeout):
        sent["url"], sent["body"] = req.full_url, json.loads(req.data)
        return io.BytesIO(json.dumps({"message": {"content": "ok"}}).encode())

    monkeypatch.setattr(iw.urllib.request, "urlopen", fake_urlopen)
    f = iw.build_facts(next(facts.itertuples()))
    assert iw.OllamaWriter(model="llama3").write(f) == "ok"
    assert sent["url"].endswith("/api/chat")
    assert sent["body"]["model"] == "llama3" and sent["body"]["stream"] is False
    assert sent["body"]["messages"] == json.loads(json.dumps(iw.build_messages(f), default=str))


def test_course_answers_audit(con, facts):
    a = iw.course_audit(sd.course_rows(con), pd.read_csv(sd.DATA / "course_llm_output.csv")["Insight"],
                        pd.read_csv(sd.DATA / "course_output_review.csv"), facts)
    assert len(a) == 10
    assert (a["n_unsupported"] > 0).sum() == 7
    assert a.set_index("product").loc["Tênis Esportivo", "n_unsupported"] == 14
    assert a["dollar_sign"].sum() == 9
    assert a["recommendation"].value_counts().to_dict() == {"keep": 5, "buy_more": 3, "cut": 2}
    assert a["cover_days"].min() == pytest.approx(289.0)
