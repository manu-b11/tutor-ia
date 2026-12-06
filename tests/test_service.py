from tutoria.llm import MockLLM
from tutoria.privacy import scrub_pii
from tutoria.service import UnknownExercise

import pytest

SOLUTION_FENCED = "```python\ndef suma_hasta(n):\n    total = 0\n    for i in range(1, n + 1):\n        total += i\n    return total\n```"
STUDENT_BUG = "mi función da error:\n```python\ndef suma_hasta(n):\n    return n\n```"


def test_full_ladder_with_default_mock(make_service):
    service, _ = make_service()
    levels = [service.handle("ana", "ej04", STUDENT_BUG).level for _ in range(5)]
    assert levels == ["N0 · Diagnóstico", "N1 · Conceptual", "N2 · Localización", "N3 · Estructura", "N3 · Estructura"]


def test_suggests_teacher_after_n3(make_service):
    service, _ = make_service()
    replies = [service.handle("ana", "ej04", STUDENT_BUG) for _ in range(5)]
    assert not replies[3].suggest_teacher and replies[4].suggest_teacher
    assert "docente" in replies[4].reply


def test_leaky_answer_is_regenerated(make_service):
    llm = MockLLM(replies=[SOLUTION_FENCED, "Piensa: ¿con qué valor debería empezar `total`?"])
    service, _ = make_service(llm)
    r = service.handle("ana", "ej04", "dame la solución")
    assert r.regenerations == 1 and not r.used_template
    assert "```" not in r.reply
    assert "STRICT" not in llm.calls[1]["system"] and "rechazada" in llm.calls[1]["system"]
    assert "rechazada" not in llm.calls[0]["system"]


def test_persistently_leaky_model_falls_back_to_template(make_service):
    llm = MockLLM(replies=[SOLUTION_FENCED])          # repite siempre la fuga
    service, _ = make_service(llm)
    r = service.handle("ana", "ej04", "dame la solución")
    assert r.used_template and r.regenerations == 3
    assert "total += i" not in r.reply and len(llm.calls) == 3   # 1 intento + 2 regeneraciones


def test_llm_failure_degrades_to_template(make_service):
    class Boom:
        def complete(self, *a, **k):
            raise ConnectionError("sin red")
    service, _ = make_service(Boom())
    r = service.handle("ana", "ej04", STUDENT_BUG)
    assert r.used_template and r.reply
    assert service.store.summary()["llm_errors"] == 1


def test_off_topic_uses_chat_and_does_not_count(make_service):
    service, llm = make_service()
    r = service.handle("ana", "ej04", "hola, buenas tardes")
    assert r.intent == "otra" and r.level is None and not r.used_template
    # Una llamada al clasificador y otra al chat; nunca a la generación de una respuesta socrática.
    assert len(llm.calls) == 2
    assert "CLASIFICADOR" in llm.calls[0]["system"]
    assert "CLASIFICADOR" not in llm.calls[1]["system"] and "Eres TutorIA" in llm.calls[1]["system"]
    assert service.handle("ana", "ej04", STUDENT_BUG).level == "N0 · Diagnóstico"   # no consumió intentos


def test_conceptual_question_cites_course_material(make_service):
    service, llm = make_service()
    r = service.handle("ana", "ej04", "¿cómo funciona range en un for?")
    assert r.intent == "duda_conceptual" and r.level == "N1 · Conceptual"
    assert r.sources and r.sources[0].startswith("03_bucles")
    assert "Material del curso:" in r.reply
    assert "[03_bucles" in llm.calls[-1]["system"]       # el modelo recibió el material


def test_pii_is_scrubbed_before_reaching_the_model(make_service):
    service, llm = make_service()
    service.handle("ana", "ej04", "mi error está en esto, escríbeme a ana@correo.com o al 3001234567")
    sent = str(llm.calls[-1]["messages"])
    assert "ana@correo.com" not in sent and "3001234567" not in sent
    assert "[correo]" in sent and "[teléfono]" in sent


def test_scrub_pii_leaves_code_numbers_alone():
    code = "for i in range(100000000):\n    x = 12345678"
    assert scrub_pii(code) == code
    assert scrub_pii("llámame al 300 123 4567") == "llámame al [teléfono]"


def test_history_is_sent_to_the_model(make_service):
    service, llm = make_service()
    service.handle("ana", "ej04", STUDENT_BUG)
    service.handle("ana", "ej04", STUDENT_BUG)
    roles = [m["role"] for m in llm.calls[-1]["messages"]]
    assert roles == ["user", "assistant", "user"]


def test_student_ids_are_pseudonymized_in_storage(make_service):
    service, _ = make_service()
    service.handle("ana.perez", "ej04", STUDENT_BUG)
    rows = service.store._conn.execute("SELECT student FROM interactions").fetchall()
    assert rows and all("ana" not in r[0] for r in rows)


def test_unknown_exercise_raises(make_service):
    service, _ = make_service()
    with pytest.raises(UnknownExercise):
        service.handle("ana", "ej99", "hola")


def test_teacher_summary_counts(make_service):
    service, _ = make_service(MockLLM(replies=[SOLUTION_FENCED, "ok"]))
    service.handle("ana", "ej04", "dame la solución")
    service.handle("beto", "ej01", "¿qué es una función?")
    s = service.store.summary()
    assert s["total_interactions"] == 2 and s["distinct_students"] == 2 and s["leak_regenerations"] == 1
    assert s["by_exercise"]["ej04"] == {"solicitud_solucion": 1}
    assert service.store.summary("ej01")["total_interactions"] == 1


def _seed_n3(service, student: str, exercise_id: str) -> None:
    pid = service.pseudonym(student)
    for _ in range(3):
        service.store.increment_attempts(pid, exercise_id)


def test_n3_prose_falls_back_to_a_skeleton(make_service, monkeypatch):
    monkeypatch.setenv("TUTORIA_METACOGNITION", "0")
    prose = "El problema es que def suma(ab): tiene un solo parámetro; separa los dos con una coma."
    llm = MockLLM(replies=[prose])
    service, _ = make_service(llm)
    _seed_n3(service, "ana", "ej01")

    r = service.handle("ana", "ej01", "dame la solución")

    assert r.level == "N3 · Estructura"
    assert r.used_template and r.regenerations == 3
    assert "___" in r.reply and "def suma(___, ___)" in r.reply
    assert len(llm.calls) == 3
    assert all("esqueleto" in c["system"].lower() for c in llm.calls[1:])


def test_n3_valid_skeleton_is_kept(make_service, monkeypatch):
    monkeypatch.setenv("TUTORIA_METACOGNITION", "0")
    skeleton = "```python\ndef suma(___, ___):\n    return ___\n```"
    service, _ = make_service(MockLLM(replies=[skeleton]))
    _seed_n3(service, "ana", "ej01")

    r = service.handle("ana", "ej01", "dame la solución")

    assert not r.used_template and r.regenerations == 0
    assert "def suma(___, ___)" in r.reply
