import pytest

from tutoria.config import Settings
from tutoria.guard import check_leak
from tutoria.misconceptions import catalog, detect, extract_code
from tutoria.service import load_exercises

EXERCISES = load_exercises(Settings().exercises_path)


def tags(message, exercise_id="ej04"):
    return [m.tag for m in detect(message, EXERCISES[exercise_id])]


def fenced(code: str) -> str:
    return f"mi código no da:\n```python\n{code}\n```"


@pytest.mark.parametrize("code,exercise_id,expected", [
    ("def suma_hasta(n):\n    for i in range(1, n + 1):\n        total = 0\n        total += i\n    return total",
     "ej04", "acumulador_reiniciado"),
    ("def suma_hasta(n):\n    total = 0\n    for i in range(1, n):\n        total += i\n    return total",
     "ej04", "rango_sin_incluir_final"),
    ("def factorial(n):\n    r = 0\n    for i in range(2, n + 1):\n        r *= i\n    return r",
     "ej06", "producto_inicia_en_cero"),
    ("def es_primo(n):\n    for d in range(2, n):\n        if n % d == 0:\n            return False\n"
     "        else:\n            return True", "ej09", "return_en_ciclo"),
    ("def suma(a, b):\n    print(a + b)", "ej01", "print_sin_return"),
    ("def es_par(n):\n    if n % 2 = 0:\n        return True", "ej02", "asignacion_en_condicion"),
    ("def f(n):\n    i = 0\n    while i < n:\n        print(i)\n    return i", "ej04", "while_sin_actualizacion"),
    ("def contar_vocales(t):\n    for l in t:\n        if l in 'aeiou':\n            c += 1\n    return c",
     "ej05", "acumulador_sin_inicializar"),
    ("def factorial(n):\n    return n * factorial(n - 1)", "ej06", "recursion_sin_caso_base"),
])
def test_detects_conceptual_errors(code, exercise_id, expected):
    assert expected in tags(fenced(code), exercise_id)


@pytest.mark.parametrize("message,expected", [
    ("me sale NameError: name 'totl' is not defined", "nombre_no_definido"),
    ("TypeError: unsupported operand type(s) for +: 'int' and 'str'", "tipos_incompatibles"),
    ("ZeroDivisionError: division by zero", "division_por_cero"),
    ("IndexError: list index out of range", "indice_fuera_de_rango"),
    ("mi programa se queda pegado, creo que es un ciclo infinito", "while_sin_actualizacion"),
])
def test_detects_from_error_messages(message, expected):
    assert expected in tags(message)


@pytest.mark.parametrize("code,exercise_id", [
    ("def suma_hasta(n):\n    total = 0\n    for i in range(1, n + 1):\n        total += i\n    return total", "ej04"),
    ("def es_par(n):\n    return n % 2 == 0", "ej02"),
    ("def factorial(n):\n    if n <= 1:\n        return 1\n    return n * factorial(n - 1)", "ej06"),
    ("def es_primo(n):\n    for d in range(2, n):\n        if n % d == 0:\n            return False\n    return True", "ej09"),
])
def test_correct_code_has_no_false_positives(code, exercise_id):
    assert tags(fenced(code), exercise_id) == []


def test_partial_snippet_does_not_guess_missing_initialization():
    assert tags("tengo esto\n    total += i\ny no me da") == []


def test_extract_code_without_fences():
    message = "hola, esto tengo\ndef f(x):\n    return x\ngracias"
    assert extract_code(message).startswith("def f(x):")


def test_questions_never_contain_runnable_solution_code():
    for ex in EXERCISES.values():
        for m in detect(fenced(ex.reference_solutions[0].replace("return", "print(") + ")"), ex):
            assert not check_leak(m.question, ex.reference_solutions).is_leak
    assert all({"concept", "title", "material"} <= set(v) for v in catalog().values())
