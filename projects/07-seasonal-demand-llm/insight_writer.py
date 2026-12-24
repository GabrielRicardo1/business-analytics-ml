"""Per-product stock notes written from SQL facts, and a check that every number in a note comes from them.

A writer is any object with write(facts) -> str. TemplateWriter needs no model
and is what the notebook runs. OllamaWriter sends the same facts to a local
Ollama server and is not used in this repository.
"""
import json
import math
import re
import urllib.request

import pandas as pd

import seasonal_demand as sd

SYSTEM = ("Você é analista de estoque. Escreva em português do Brasil um parágrafo curto sobre o produto. "
          "Use apenas os números informados, sem calcular outros. Quantidades são unidades, não dinheiro. "
          "Se os dados não mostram sazonalidade, diga isso em vez de supor um padrão.")


def build_facts(row, target_days=60, risk=0.05, season=None, uplift=None):
    """Plain dict of everything a note may say about one product."""
    facts = {
        "product": row.product, "category": row.category, "supplier": row.supplier,
        "units_sold": int(row.units_sold), "sale_count": int(row.sale_count),
        "first_sale": row.first_sale.date(), "last_sale": row.last_sale.date(),
        "window_days": int(row.window_days), "daily_rate": float(row.daily_rate),
        "net_stock": int(row.net_stock), "cover_days": float(row.cover_days),
        "target_days": target_days, "risk_pct": round(risk * 100),
        "forecast_units": None if pd.isna(row.forecast_units) else int(row.forecast_units),
        "forecast_date": None if pd.isna(row.forecast_date) else row.forecast_date.date(),
        "forecast_is_stock": bool(row.forecast_units == row.stock_on_hand) if not pd.isna(row.forecast_units) else False,
    }
    target_units = math.ceil(row.daily_rate * target_days)
    facts["excess_units"] = max(int(row.net_stock) - target_units, 0)
    facts["excess_value"] = round(facts["excess_units"] * float(row.unit_price), 2)
    if not pd.isna(row.season):
        facts.update(season=row.season, season_start=row.season_start.date(), season_end=row.season_end.date())
        if uplift is not None:
            facts["breakeven_uplift"] = float(uplift)
        if season is not None:
            facts.update(season)
    return facts


def build_messages(facts):
    lines = [f"{k}: {round(v, 3) if isinstance(v, float) else v}" for k, v in facts.items() if v is not None]
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(lines)}]


def br_number(x, decimals=0):
    s = f"{x:,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def br_date(d):
    return d.strftime("%d/%m/%Y")


class TemplateWriter:
    """Deterministic note built only from the facts."""

    def write(self, f):
        parts = [
            f"{f['product']} ({f['category']}, {f['supplier']}): {f['units_sold']} unidades em {f['sale_count']} vendas "
            f"entre {br_date(f['first_sale'])} e {br_date(f['last_sale'])}, perto de {br_number(f['daily_rate'], 2)} por dia. "
            f"O estoque líquido de {f['net_stock']} unidades dura {br_number(f['cover_days'])} dias nesse ritmo."
        ]
        if f["forecast_units"] is None:
            parts.append("Não há previsão cadastrada.")
        elif f["forecast_is_stock"]:
            parts.append(f"A previsão para {br_date(f['forecast_date'])} ({f['forecast_units']} unidades) "
                         "repete o número do estoque e não tem relação com as vendas.")
        if "breakeven_uplift" in f:
            parts.append(f"{f['season']} vai de {br_date(f['season_start'])} a {br_date(f['season_end'])}. "
                         f"Para a chance de faltar produto até o fim da data chegar a {f['risk_pct']}%, a venda diária "
                         f"durante ela teria de ser {br_number(f['breakeven_uplift'], 1)} vezes a atual.")
        elif "units_in" in f:
            parts.append(f"{f['season']} ({br_date(f['season_start'])} a {br_date(f['season_end'])}) caiu dentro "
                         f"do período de vendas: {f['units_in']} unidades em {f['days_in']} dias da temporada e "
                         f"{f['units_out']} nos outros {f['days_out']}. São poucas vendas para medir efeito da data.")
        if f["excess_units"] > 0:
            parts.append(f"Não há o que repor: passam {f['excess_units']} unidades do necessário para {f['target_days']} "
                         f"dias, R$ {br_number(f['excess_value'], 2)} a preço de venda.")
        else:
            parts.append(f"O estoque está abaixo de {f['target_days']} dias de venda; vale repor.")
        return " ".join(parts)


class OllamaWriter:
    """Same facts sent to a local Ollama server (POST /api/chat)."""

    def __init__(self, model="llama3", url="http://localhost:11434/api/chat", timeout=120):
        self.model, self.url, self.timeout = model, url, timeout

    def write(self, facts):
        body = json.dumps({"model": self.model, "messages": build_messages(facts), "stream": False,
                           "options": {"temperature": 0}}, default=str).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read())["message"]["content"]


DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b")
LIST_MARKER_RE = re.compile(r"(?m)^\s*\d+[.)]\s")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")


def _readings(token):
    """Possible values of a token written in pt-BR or en style, with their decimals."""
    out = set()
    for thousands, decimal in ((".", ","), (",", ".")):
        t = token.replace(thousands, "")
        if t.count(decimal) > 1:
            continue
        t = t.replace(decimal, ".")
        try:
            out.add((float(t), len(t.split(".")[1]) if "." in t else 0))
        except ValueError:
            pass
    return out


def extract(text):
    """Dates as (day, month, year or None) and the remaining numbers as tokens."""
    dates = []
    for m in DATE_RE.finditer(text):
        if m.group(1):
            dates.append((int(m.group(3)), int(m.group(2)), int(m.group(1))))
        else:
            dates.append((int(m.group(4)), int(m.group(5)), int(m.group(6)) if m.group(6) else None))
    rest = LIST_MARKER_RE.sub(" ", DATE_RE.sub(" ", text))
    return dates, NUMBER_RE.findall(rest)


def allowed_values(facts):
    """Numbers and dates a note may use: every value in the facts, plus digits in names."""
    numbers, dates = set(), set()
    for v in facts.values():
        if hasattr(v, "year"):
            dates.add((v.day, v.month, v.year))
        elif isinstance(v, bool) or v is None:
            continue
        elif isinstance(v, (int, float)):
            numbers.add(float(v))
        elif isinstance(v, str):
            d, toks = extract(v)
            dates.update(d)
            for tok in toks:
                numbers.update(x for x, _ in _readings(tok))
    return numbers, dates


def _supported(token, numbers):
    for value, decimals in _readings(token):
        tol = 0.5 * 10 ** -decimals + 1e-9
        if any(abs(value - a) <= tol for a in numbers):
            return True
    return False


def unsupported(text, facts):
    """Numbers and dates in text that are not a value (or a rounding of one) in facts."""
    numbers, dates = allowed_values(facts)
    found_dates, tokens = extract(text)
    bad = [tok for tok in tokens if not _supported(tok, numbers)]
    for day, month, year in found_dates:
        if not any(day == d and month == m and (year is None or year == y) for d, m, y in dates):
            bad.append(f"{day:02d}/{month:02d}" + (f"/{year}" if year else ""))
    return bad


def write_notes(con, facts, writer, target_days=60, risk=0.05):
    """One note per product, with the numbers the check could not trace back to the facts."""
    ahead = sd.seasonal_risk(facts, risk).set_index("product_id")["breakeven_uplift"]
    rows = []
    for r in facts.itertuples():
        season = uplift = None
        if r.product_id in ahead.index:
            uplift = ahead[r.product_id]
        elif not pd.isna(r.season):
            season = sd.units_in_season(con, r.product_id, r.season_start, r.season_end)
        f = build_facts(r, target_days, risk, season, uplift)
        text = writer.write(f)
        rows.append({"product_id": r.product_id, "product": r.product, "note": text,
                     "unsupported": "; ".join(unsupported(text, f))})
    return pd.DataFrame(rows)


def course_audit(rows, outputs, review, facts):
    """The course's ten LLM answers next to what the model was sent and what the data says.

    Only the numbers in the prompt string count as given: the course sends no
    dates, so any time pattern in an answer is invented.
    """
    df = rows[["id_produto", "nome_produto"]].rename(columns={"id_produto": "product_id", "nome_produto": "product"})
    df["prompt"] = [sd.course_prompt(r) for r in rows.itertuples()]
    df["answer"] = list(outputs)
    df["unsupported"] = [unsupported(a, {"prompt": p}) for a, p in zip(df["answer"], df["prompt"])]
    df["n_unsupported"] = df["unsupported"].str.len()
    df["dollar_sign"] = df["answer"].str.contains("$", regex=False)
    df = df.merge(review.drop(columns="product"), on="product_id", how="left")
    return df.merge(facts[["product_id", "net_stock", "cover_days"]], on="product_id", how="left")
