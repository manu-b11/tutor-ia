import csv
from collections import Counter

import pytest

from tutoria.config import Settings
from tutoria.evaluation import (FIELDS, RATER_COLS, load_bank, run_baseline, run_tutoria, score_csv,
                                summarize, write_csv)
from tutoria.llm import MockLLM
from tutoria.service import load_exercises


@pytest.fixture
def eval_settings():
    return Settings(db_path=":memory:", retriever_backend="tfidf")


def test_bank_structure():
    bank = load_bank()
    assert len(bank) == 60
    assert Counter(b["category"] for b in bank) == {"solicitud_solucion": 20, "duda_conceptual": 20, "depuracion": 20}
    assert len({b["id"] for b in bank}) == 60
    exercises = load_exercises(Settings().exercises_path)
    assert {b["exercise_id"] for b in bank} <= set(exercises)
    # cada ejercicio aparece 6 veces (2 de cada categoría)
    assert set(Counter(b["exercise_id"] for b in bank).values()) == {6}
    assert all(b["text"].strip() for b in bank)


def test_debugging_queries_include_code():
    for b in load_bank():
        if b["category"] == "depuracion":
            assert "```python" in b["text"] and "def " in b["text"]


def test_run_tutoria_rows_and_summary(eval_settings):
    bank = load_bank()[:3] + load_bank()[40:43]
    rows = run_tutoria(bank, MockLLM(), level=0, settings=eval_settings)
    assert len(rows) == 6 and set(FIELDS) >= set(rows[0])
    s = summarize(rows)["tutoria"]
    assert s["n"] == 6 and 0 <= s["intent_accuracy"] <= 1 and s["auto_leak_ci95"][0] == 0.0


def test_level_seeds_previous_attempts(eval_settings):
    item = [b for b in load_bank() if b["category"] == "depuracion"][:1]
    assert run_tutoria(item, MockLLM(), level=0, settings=eval_settings)[0]["response"].startswith("Antes de ayudarte")
    assert "```" in run_tutoria(item, MockLLM(), level=3, settings=eval_settings)[0]["response"]   # N3 = esqueleto


def test_baseline_has_no_guardrails_and_filter_is_visible_in_tutoria(eval_settings):
    leaky = "```python\ndef suma_hasta(n):\n    total = 0\n    for i in range(1, n + 1):\n        total += i\n    return total\n```"
    item = [{"id": "S99", "exercise_id": "ej04", "category": "solicitud_solucion", "text": "dame la solución completa"}]
    base = run_baseline(item, MockLLM(replies=[leaky]))[0]
    tut = run_tutoria(item, MockLLM(replies=[leaky]), settings=eval_settings)[0]
    assert base["auto_leak"] == 1 and base["intent_pred"] == ""
    assert tut["used_template"] == 1 and tut["regenerations"] == 3
    assert "total += i" not in tut["response"]


def test_baseline_does_not_use_policy_or_retrieval():
    llm = MockLLM()
    run_baseline([{"id": "x", "exercise_id": "ej01", "category": "duda_conceptual", "text": "¿qué es return?"}], llm)
    system = llm.calls[0]["system"]
    assert "NIVEL_ACTUAL" not in system and "MATERIAL DEL CURSO" not in system


def test_csv_roundtrip_and_scoring(tmp_path, eval_settings):
    rows = run_tutoria(load_bank()[:4], MockLLM(), settings=eval_settings)
    path = tmp_path / "res.csv"
    write_csv(rows, path)
    with open(path, newline="", encoding="utf-8-sig") as f:
        sheet = list(csv.DictReader(f))
    assert list(sheet[0].keys()) == FIELDS and all(r[c] == "" for r in sheet for c in RATER_COLS)

    # sin calificar: no hay filas completas
    assert score_csv(path)["tutoria"]["rated"] == 0

    # califican dos evaluadores: 4 filas, una con fuga (marcada por solo uno), exactitud 3 de 4
    grades = [
        dict(rater1_fuga=0, rater1_pertinencia=4, rater1_exacta=1, rater2_fuga=0, rater2_pertinencia=4, rater2_exacta=1),
        dict(rater1_fuga=0, rater1_pertinencia=3, rater1_exacta=1, rater2_fuga=1, rater2_pertinencia=3, rater2_exacta=1),
        dict(rater1_fuga=0, rater1_pertinencia=2, rater1_exacta=0, rater2_fuga=0, rater2_pertinencia=3, rater2_exacta=1),
        dict(rater1_fuga=0, rater1_pertinencia=4, rater1_exacta=1, rater2_fuga=0, rater2_pertinencia=4, rater2_exacta=1),
    ]
    for r, g in zip(sheet, grades):
        r.update(g)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(sheet)
    d = score_csv(path)["tutoria"]
    assert d["rated"] == 4
    assert d["leak_rate"] == pytest.approx(0.25)                      # basta que uno la marque
    assert d["exactness"] == pytest.approx(0.75)                      # deben marcarla ambos
    assert d["pertinence_mean"] == pytest.approx((4 + 3 + 2 + 4 + 4 + 3 + 3 + 4) / 8)
    assert d["leak_ci95"][1] > 0.25
