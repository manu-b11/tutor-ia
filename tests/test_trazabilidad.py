from tutoria.config import Settings
from tutoria.llm import MockLLM
from tutoria.models import Exercise
from tutoria.service import TutorService
from tutoria.store import Store
from tutoria.trazabilidad import exercise_hash

EX = Exercise("e1", "Suma", "Suma una lista.", ["def suma(xs):\n    t = 0\n    for x in xs:\n        t += x\n    return t"], [])


class NoRetriever:
    def search(self, query, top_k, min_score):
        return []


class FailingLLM:
    def complete(self, system, messages, temperature=0.3):
        raise RuntimeError("sin conexión")


def make(llm=None, **settings_kwargs):
    settings = Settings(**settings_kwargs)
    return TutorService(settings, Store(":memory:"), NoRetriever(), llm or MockLLM(), {EX.id: EX},
                        metacognition=False)


def attempts(service):
    return service.store.get_attempts(service.pseudonym("est1"), "e1")


def test_fallo_del_modelo_no_cuenta_intento():
    s = make(FailingLLM())
    r = s.handle("est1", "e1", "dame la solucion")
    assert r.used_template and "problema técnico" in r.reply
    assert attempts(s) == 0
    again = s.handle("est1", "e1", "dame la solucion")
    assert again.level == r.level


def test_respuesta_exitosa_cuenta_intento_y_explica():
    s = make()
    r = s.handle("est1", "e1", "dame la solucion")
    assert attempts(s) == 1
    assert "N0" in r.explanation and "0 intento" in r.explanation


def test_traza_guardada_con_filtro_y_versiones():
    s = make(trace_detail=True)
    s.handle("est1", "e1", "dame la solucion")
    trace = s.traces("est1", "e1", detail=True)[0]
    assert trace["intent"] == "solicitud_solucion" and trace["level"] == 0
    assert trace["filter_log"][0]["is_leak"] is False
    assert {"app", "prompts", "rules", "taxonomy", "graph", "exercises", "exercise", "llm"} <= set(trace["versions"])
    assert trace["rules"]["attempts_before"] == 0 and trace["rules"]["counts_as_attempt"] is True


def test_traza_en_fallo_registra_error():
    s = make(FailingLLM(), trace_detail=True)
    s.handle("est1", "e1", "dame la solucion")
    trace = s.traces("est1", detail=True)[0]
    assert trace["llm_error"] is True and trace["filter_log"][0]["error"] is True
    assert trace["rules"]["counts_as_attempt"] is False


def test_resumen_por_defecto_no_devuelve_query_ni_reply():
    s = make()
    s.handle("est1", "e1", "dame la solucion")
    trace = s.traces("est1", "e1")[0]
    assert "query" not in trace and "reply" not in trace
    assert "filter_log" not in trace and "versions" not in trace
    assert {"id", "ts", "exercise", "intent", "level", "explanation",
            "regenerations", "used_template", "llm_error", "sources"} <= set(trace)


def test_detail_solo_si_esta_habilitado():
    s = make(trace_detail=True)
    s.handle("est1", "e1", "dame la solucion")
    assert "query" in s.traces("est1", "e1", detail=True)[0]
    # Sin pedir detail sigue siendo resumen.
    assert "query" not in s.traces("est1", "e1")[0]


def test_detail_se_ignora_en_produccion():
    s = make(environment="production", pseudonym_salt="sal-larga-y-secreta",
             teacher_token="clave-del-docente", auth_required=True,
             auth_secret="secreto-de-produccion", trace_detail=True)
    s.handle("est1", "e1", "dame la solucion")
    assert "query" not in s.traces("est1", "e1", detail=True)[0]


def test_vista_docente_no_expone_estudiante():
    s = make()
    s.handle("est1", "e1", "dame la solucion")
    rows = s.teacher_traces("e1")
    assert len(rows) == 1 and "student" not in rows[0]
    assert "query" not in rows[0] and "reply" not in rows[0]


def test_todas_las_respuestas_tienen_traza():
    s = make()
    s.handle("est1", "e1", "hola")
    s.handle("est1", "e1", "que es un ciclo for")
    assert len(s.traces("est1", "e1")) == 2


def test_hash_del_ejercicio_cambia_con_el_enunciado():
    other = Exercise("e1", "Suma", "Otro enunciado.", EX.reference_solutions, [])
    assert exercise_hash(EX) != exercise_hash(other)
