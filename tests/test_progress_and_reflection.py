import pytest

from tutoria import ethics
from tutoria.intent import classify_by_rules
from tutoria.models import Intent

BUG_RESET = ("no me da el resultado:\n```python\ndef suma_hasta(n):\n    for i in range(1, n + 1):\n"
             "        total = 0\n        total += i\n    return total\n```")


@pytest.mark.parametrize("text", ["ya funcionó", "ya me funcionó, gracias", "lo logré!", "ya quedó listo",
                                  "ya lo resolví"])
def test_closure_is_detected(text):
    assert classify_by_rules(text) is Intent.CIERRE


@pytest.mark.parametrize("text", ["ya me sale el error", "ya no funciona"])
def test_closure_does_not_hide_errors(text):
    assert classify_by_rules(text) is Intent.DEPURACION


def test_closure_asks_reflection_and_saves_answer(make_service):
    service, llm = make_service()
    r = service.handle("ana", "ej04", "ya lo resolví")
    assert r.intent == "cierre" and r.level is None
    assert "¿Qué concepto aprendiste" in r.reply
    r2 = service.handle("ana", "ej04", "aprendí a inicializar el total antes del ciclo")
    assert r2.intent == "reflexion" and "reflexión" in r2.reply
    assert llm.calls == []                      # ni el cierre ni la reflexión llaman al modelo
    progress = service.progress("ana")
    assert progress["totals"]["resolved"] == 1 and progress["totals"]["reflections"] == 1


def test_misconception_hint_appears_from_n1_and_is_logged(make_service):
    service, llm = make_service()
    first = service.handle("ana", "ej04", BUG_RESET)              # N0: solo diagnóstico
    assert first.misconceptions and "Posible confusión" not in first.reply
    assert "Acumulador reiniciado" not in llm.calls[-1]["system"]
    second = service.handle("ana", "ej04", BUG_RESET)             # N1: pista sobre el concepto
    assert "Posible confusión: Acumulador reiniciado dentro del ciclo" in second.reply
    assert "03_bucles › Acumuladores" in second.sources
    assert "Acumulador reiniciado" in llm.calls[-1]["system"]
    assert "total = 0" not in second.reply.split("Posible confusión")[1]   # la pista no corrige el código


def test_progress_marks_concept_needing_practice_and_recommends(make_service):
    service, _ = make_service()
    service.handle("ana", "ej04", BUG_RESET)
    p = service.progress("ana")
    status = {c["id"]: c["status"] for c in p["concepts"]}
    assert status["acumuladores"] == "necesita_practica"
    assert status["listas"] == "sin_iniciar"
    rec = next(r for r in p["recommendations"] if r["concept"] == "acumuladores")
    assert rec["material"] == "03_bucles › Acumuladores" and "ej04" in rec["next_exercises"]
    ex4 = next(e for e in p["exercises"] if e["id"] == "ej04")
    assert ex4["misconceptions"][0]["tag"] == "acumulador_reiniciado"


def test_resolving_clears_pending_errors(make_service):
    service, _ = make_service()
    service.handle("ana", "ej04", BUG_RESET)
    service.handle("ana", "ej04", "ya funcionó")
    status = {c["id"]: c["status"] for c in service.progress("ana")["concepts"]}
    assert status["acumuladores"] == "dominado"


def test_progress_is_per_student(make_service):
    service, _ = make_service()
    service.handle("ana", "ej04", BUG_RESET)
    assert service.progress("beto")["totals"]["interactions"] == 0


def test_teacher_dashboard_aggregates_without_identifiers(make_service):
    service, _ = make_service()
    service.handle("ana", "ej04", BUG_RESET)
    service.handle("beto", "ej04", BUG_RESET)
    service.handle("beto", "ej02", "qué es el operador módulo")
    service.complete_onboarding("ana", {q["id"]: q["answer"] for q in ethics.ONBOARDING["quiz"]})
    d = service.dashboard()
    assert d["totals"]["students"] == 2 and d["totals"]["onboarding_completed"] == 1
    assert d["misconceptions"][0]["tag"] == "acumulador_reiniciado" and d["misconceptions"][0]["students"] == 2
    assert {"id": "acumuladores"}.items() <= d["concepts_needing_practice"][0].items()
    assert d["concepts_needing_practice"][0]["students"] == 2
    assert any(doubt["intent"] == "duda_conceptual" for doubt in d["recent_doubts"])
    serialized = repr(d)
    assert "ana" not in serialized and "beto" not in serialized


def test_onboarding_requires_all_answers_correct(make_service):
    service, _ = make_service()
    right = {q["id"]: q["answer"] for q in ethics.ONBOARDING["quiz"]}
    wrong = {**right, "q1": 0}
    result = service.complete_onboarding("ana", wrong)
    assert not result["passed"] and not service.onboarding_done("ana")
    assert any(not f["correct"] for f in result["feedback"])
    assert service.complete_onboarding("ana", right)["passed"] and service.onboarding_done("ana")


def test_public_onboarding_content_hides_answers():
    content = ethics.public_content()
    assert content["sections"] and content["quiz"]
    assert all("answer" not in q and "explanation" not in q for q in content["quiz"])
