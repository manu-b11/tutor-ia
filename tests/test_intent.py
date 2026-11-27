import pytest

from tutoria.intent import classify, classify_by_rules
from tutoria.models import Intent


@pytest.mark.parametrize("text", [
    "dame el código del ejercicio 3",
    "Dame la solución por favor",
    "resuélveme este ejercicio",
    "necesito la respuesta completa",
    "escríbeme la función que suma",
    "hazme el ejercicio",
    "no funciona, dame el código completo",   # solicitud gana sobre depuración
])
def test_solution_requests(text):
    assert classify_by_rules(text) is Intent.SOLUCION


@pytest.mark.parametrize("text", [
    "me sale un SyntaxError en mi código",
    "mi función no funciona",
    "```python\ndef suma(a, b):\n    return a - b\n```\n¿por qué falla?",
    "def suma(a,b):\n    print(a+b)",
])
def test_debugging(text):
    assert classify_by_rules(text) is Intent.DEPURACION


@pytest.mark.parametrize("text", [
    "¿qué es un bucle for?",
    "para qué sirve el return",
    "explícame la diferencia entre = y ==",
    "como funciona range",
])
def test_conceptual(text):
    assert classify_by_rules(text) is Intent.CONCEPTUAL


def test_no_rule_without_llm_is_otra():
    assert classify("hola, buenas tardes") is Intent.OTRA


class FakeLLM:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.calls = answer, fail, 0

    def complete(self, system, messages, temperature=0.3):
        self.calls += 1
        if self.fail:
            raise RuntimeError("sin red")
        return self.answer


def test_llm_fallback_used_only_when_rules_fail():
    llm = FakeLLM("depuracion")
    assert classify("ayúdame con mi tarea de listas", llm) is Intent.DEPURACION
    assert llm.calls == 1
    classify("¿qué es una lista?", llm)       # lo resuelven las reglas
    assert llm.calls == 1


def test_llm_garbage_or_failure_is_otra():
    assert classify("hola", FakeLLM("no sé qué decirte")) is Intent.OTRA
    assert classify("hola", FakeLLM(fail=True)) is Intent.OTRA
    assert classify("hola", FakeLLM("  Depuracion.\n")) is Intent.DEPURACION  # tolera formato
