from tutoria.config import Settings
from tutoria.llm import MockLLM
from tutoria.metacognition import PRE_PROMPT, POST_PROMPT, analyze_post, analyze_pre, parse_skip
from tutoria.models import Exercise
from tutoria.service import TutorService
from tutoria.store import Store

EX = Exercise("e1", "Suma", "Suma una lista.", ["def suma(xs):\n    t = 0\n    for x in xs:\n        t += x\n    return t"], [])


class NoRetriever:
    def search(self, query, top_k, min_score):
        return []


def make(metacognition=True):
    return TutorService(Settings(), Store(":memory:"), NoRetriever(), MockLLM(), {EX.id: EX},
                        metacognition=metacognition)


def ask(service, text):
    return service.handle("est1", "e1", text)


def reach_n2(service):
    ask(service, "dame la solucion")
    ask(service, "dame la solucion")


def attempts(service):
    return service.store.get_attempts(service.pseudonym("est1"), "e1")


def test_analisis_previo():
    full = analyze_pre("Creo que falla porque el ciclo no acumula; me sale 0 y voy a imprimir la variable")
    assert full.hypothesis and full.evidence and full.next_action and full.useful
    assert not analyze_pre("no se").useful
    assert analyze_pre("no se").missing


def test_analisis_posterior():
    assert analyze_post("Cambie el acumulador; probaria con una lista vacia").transfer
    assert not analyze_post("Ya quedo").transfer


def test_omitir_con_razon():
    assert parse_skip("omitir: no tengo tiempo") == "no tengo tiempo"
    assert parse_skip("Omitir") == "sin razón indicada"
    assert parse_skip("creo que falla el ciclo") is None


def test_solicita_reflexion_antes_de_n2():
    s = make()
    reach_n2(s)
    r = ask(s, "dame la solucion")
    assert r.reply == PRE_PROMPT and r.level is None
    assert attempts(s) == 2


def test_omitir_registra_razon_y_continua():
    s = make()
    reach_n2(s)
    ask(s, "dame la solucion")
    r = ask(s, "omitir: ya lo tengo casi")
    assert "seguimos sin la reflexión" in r.reply and r.level == "N2 · Localización"
    assert attempts(s) == 3
    assert s.store.metacognition_stats()["pre_skipped"] == 1


def test_hipotesis_util_se_responde_antes_de_otra_pista():
    s = make()
    reach_n2(s)
    ask(s, "dame la solucion")
    r = ask(s, "Creo que falla porque el ciclo no acumula; me sale 0 y voy a imprimir la variable")
    assert r.reply.startswith("Gracias por explicar tu razonamiento: tu hipótesis")
    assert r.level == "N1 · Conceptual" and attempts(s) == 2
    nxt = ask(s, "dame la solucion")
    assert nxt.level == "N2 · Localización" and attempts(s) == 3


def test_reflexion_incompleta_no_bloquea():
    s = make()
    reach_n2(s)
    ask(s, "dame la solucion")
    r = ask(s, "no se")
    assert "Para la próxima vez" in r.reply and r.level == "N2 · Localización"


def test_reflexion_posterior_y_medicion():
    s = make()
    reach_n2(s)
    ask(s, "dame la solucion")
    ask(s, "Creo que falla porque el ciclo no acumula; me sale 0 y voy a imprimir la variable")
    ask(s, "dame la solucion")
    assert ask(s, "ya me funciono").reply == POST_PROMPT
    ask(s, "Cambie el acumulador; probaria con una lista vacia y otros valores")
    stats = s.store.metacognition_stats()
    assert stats["groups"]["completa"]["n"] == 1
    assert stats["groups"]["completa"]["resolved"] == 1
    assert stats["groups"]["completa"]["with_transfer"] == 1
    assert stats["post_with_transfer"] == 1


def test_desactivada_no_pide_reflexion():
    s = make(metacognition=False)
    reach_n2(s)
    r = ask(s, "dame la solucion")
    assert r.level == "N2 · Localización"
