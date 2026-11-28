"""Detección de errores conceptuales en el código del estudiante.

No basta con saber que el código falla: el detector intenta identificar la causa
probable (confundir asignación con comparación, reiniciar un acumulador, un
`return` dentro del ciclo, etc.) y propone una PREGUNTA sobre el concepto, sin
corregir el código. Funciona con reglas sobre el árbol sintáctico (`ast`) y
sobre el texto del mensaje de error; no usa el modelo de lenguaje.
"""
from __future__ import annotations

import ast
import re
import textwrap
import unicodedata
from dataclasses import asdict, dataclass

from .models import Exercise


@dataclass(frozen=True)
class Misconception:
    tag: str
    concept: str      # id de concepts.CONCEPTS
    title: str        # nombre corto para el estudiante y el docente
    question: str     # pregunta socrática; nunca incluye la corrección
    material: str     # sección del material relacionada

    def as_dict(self) -> dict:
        return asdict(self)


_CATALOG = {
    "asignacion_en_condicion": ("condicionales", "Asignación (=) en lugar de comparación (==)",
                                "En la condición de tu `if` o `while` hay un solo `=`. ¿Ese símbolo guarda un valor "
                                "o pregunta si dos valores son iguales?", "02_condicionales › Comparaciones"),
    "acumulador_reiniciado": ("acumuladores", "Acumulador reiniciado dentro del ciclo",
                              "Fíjate en la línea donde le das el valor inicial a `{name}`. ¿Se ejecuta una sola vez "
                              "o en cada vuelta del ciclo?", "03_bucles › Acumuladores"),
    "producto_inicia_en_cero": ("acumuladores", "Producto que empieza en 0",
                                "`{name}` empieza en 0 y luego se multiplica. ¿Qué resultado da cualquier número "
                                "multiplicado por 0?", "03_bucles › Acumuladores"),
    "acumulador_sin_inicializar": ("acumuladores", "Acumulador sin valor inicial",
                                   "Usas `{name}` para acumular, pero ¿en qué línea le das su valor inicial antes "
                                   "del ciclo?", "03_bucles › Acumuladores"),
    "rango_sin_incluir_final": ("ciclos", "El rango no incluye el último valor",
                                "Haz una traza con n = 3: ¿qué valores toma la variable de tu ciclo con ese `range`? "
                                "¿Aparece el 3?", "03_bucles › El bucle for y range"),
    "return_en_ciclo": ("ciclos", "return dentro del ciclo",
                        "Tu función tiene un `return` dentro del ciclo. ¿Cuántas vueltas alcanza a dar el ciclo "
                        "antes de que la función termine? ¿Puedes decidir con un solo elemento?",
                        "08_trazas_y_depuracion › Errores de lógica frecuentes"),
    "while_sin_actualizacion": ("ciclos", "Ciclo while que no cambia su condición",
                                "¿Qué línea dentro de tu `while` cambia el valor que se revisa en la condición? "
                                "Si nada la cambia, ¿cuándo se detiene el ciclo?", "03_bucles › El bucle while"),
    "print_sin_return": ("funciones", "print en lugar de return",
                         "Tu función muestra el resultado con `print`, pero no lo devuelve. ¿Qué recibe quien llama "
                         "a la función si no hay `return`?", "04_funciones › Parámetros y return"),
    "recursion_sin_caso_base": ("recursion", "Recursión sin caso base",
                                "Tu función se llama a sí misma. ¿En qué caso deja de hacerlo?",
                                "04_funciones › Recursión"),
    "error_sintaxis": ("depuracion", "Error de sintaxis",
                       "Python no entiende cómo está escrita una línea. Revisa la línea señalada y la anterior: "
                       "¿falta un `:` al final o quedó un paréntesis o una comilla sin cerrar?",
                       "06_errores_comunes › SyntaxError"),
    "error_sangria": ("depuracion", "Sangría inconsistente",
                      "¿Todas las líneas del mismo bloque tienen la misma sangría? ¿Mezclaste espacios y tabuladores?",
                      "06_errores_comunes › IndentationError"),
    "nombre_no_definido": ("variables", "Nombre no definido",
                           "¿El nombre que señala el error está escrito igual (con las mismas mayúsculas) donde lo "
                           "creas y donde lo usas? ¿Existe antes de usarlo?", "06_errores_comunes › NameError"),
    "tipos_incompatibles": ("variables", "Tipos incompatibles",
                            "¿Qué tipo tiene cada valor en la línea del error? Puedes revisarlo con `type()`.",
                            "06_errores_comunes › TypeError"),
    "division_por_cero": ("listas", "División por cero",
                          "¿Qué pasa con tu división cuando la lista está vacía? ¿Puedes revisar ese caso antes de dividir?",
                          "05_cadenas_y_listas › Listas"),
    "indice_fuera_de_rango": ("listas", "Índice fuera de rango",
                              "Si la lista tiene `len(lista)` elementos y se cuenta desde 0, ¿cuál es la última "
                              "posición válida?", "05_cadenas_y_listas › Listas"),
}


def make(tag: str, **fmt) -> Misconception:
    concept, title, question, material = _CATALOG[tag]
    return Misconception(tag, concept, title, question.format(**fmt) if fmt else question, material)


def catalog() -> dict[str, dict]:
    """Catálogo público (para el panel docente)."""
    return {tag: {"concept": c, "title": t, "material": m} for tag, (c, t, _q, m) in _CATALOG.items()}


# ---------------------------------------------------------------------------
# Extracción del código del mensaje
# ---------------------------------------------------------------------------

_FENCE = re.compile(r"```[^\n]*\n(.*?)(?:```|$)", re.DOTALL)
_CODE_LINE = re.compile(
    r"^\s*(def |for |while |if |elif |else\s*:|return\b|print\(|import |class |[A-Za-z_]\w*\s*([+\-*/%]?=)[^=])"
)


def extract_code(message: str) -> str:
    """Código dentro de bloques ``` o, si no hay, las líneas que parecen código."""
    blocks = _FENCE.findall(message)
    if blocks:
        return "\n".join(textwrap.dedent(b) for b in blocks)
    lines = message.splitlines()
    start = next((i for i, line in enumerate(lines) if _CODE_LINE.match(line)), None)
    if start is None:
        return ""
    code_lines = [line for line in lines[start:] if line.strip()]
    return textwrap.dedent("\n".join(code_lines))


# ---------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------

_ASSIGN_IN_COND = re.compile(r"^\s*(if|elif|while)\b[^#\n]*?[^=!<>:]=(?!=)")

_ERROR_TEXT = [
    (re.compile(r"\bsyntaxerror\b|\berror de sintaxis\b"), "error_sintaxis"),
    (re.compile(r"\bindentationerror\b|\berror de sangria\b"), "error_sangria"),
    (re.compile(r"\bnameerror\b|\bis not defined\b|\bno esta definid"), "nombre_no_definido"),
    (re.compile(r"\btypeerror\b|\bunsupported operand\b"), "tipos_incompatibles"),
    (re.compile(r"\bzerodivisionerror\b|\bdivision (by|por) (zero|cero)\b"), "division_por_cero"),
    (re.compile(r"\bindexerror\b|\bindex out of range\b|\bfuera de rango\b"), "indice_fuera_de_rango"),
    (re.compile(r"\brecursionerror\b|\bmaximum recursion depth\b"), "recursion_sin_caso_base"),
    (re.compile(r"\bbucle infinito\b|\bciclo infinito\b|\bno (para|termina|se detiene)\b|\bse queda (pegado|cargando)\b"),
     "while_sin_actualizacion"),
]


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def _names_in(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _assigned_names(nodes: list[ast.stmt]) -> set[str]:
    names: set[str] = set()
    for stmt in nodes:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    names |= {x.id for x in ast.walk(t) if isinstance(x, ast.Name)}
            elif isinstance(n, (ast.AugAssign, ast.AnnAssign)) and isinstance(n.target, ast.Name):
                names.add(n.target.id)
            elif isinstance(n, ast.For):
                names |= {x.id for x in ast.walk(n.target) if isinstance(x, ast.Name)}
            elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute):
                # lista.append(x) / pila.pop() modifican el objeto referido por el nombre
                if isinstance(n.value.func.value, ast.Name):
                    names.add(n.value.func.value.id)
    return names


def _const_assign_targets(stmts: list[ast.stmt]) -> dict[str, object]:
    """Nombres a los que se asigna una constante en estas sentencias (sin bajar a ciclos anidados)."""
    out: dict[str, object] = {}
    for stmt in stmts:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, (ast.Constant, ast.List)):
            value = stmt.value.value if isinstance(stmt.value, ast.Constant) else []
            for t in stmt.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = value
        elif isinstance(stmt, ast.If):
            out.update(_const_assign_targets(stmt.body))
            out.update(_const_assign_targets(stmt.orelse))
    return out


def _aug_targets(node: ast.AST) -> dict[str, ast.operator]:
    return {n.target.id: n.op for n in ast.walk(node)
            if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name)}


def _ends_with_return(stmts: list[ast.stmt]) -> bool:
    return bool(stmts) and isinstance(stmts[-1], ast.Return)


def _wants_inclusive_end(exercise: Exercise | None) -> bool:
    if exercise is None:
        return False
    text = _normalize(f"{exercise.title} {exercise.statement}")
    return bool(re.search(r"\binclusive\b|\bhasta n\b|\bde 1 a n\b|\bdesde 1 hasta\b", text))


def _check_scope(fn: ast.AST, name: str, params: set[str], body: list[ast.stmt], is_function: bool,
                 exercise: Exercise | None, found: dict[str, Misconception]) -> None:
    """Revisa una función (o un fragmento suelto, con `is_function=False`)."""
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    has_value_return = any(isinstance(n, ast.Return) and n.value is not None for n in ast.walk(fn))

    # En un fragmento suelto no se puede saber si falta el return o la inicialización:
    # el estudiante suele pegar solo una parte del código.
    if is_function and any(c.func.id == "print" for c in calls) and not has_value_return:
        found.setdefault("print_sin_return", make("print_sin_return"))

    if is_function and any(c.func.id == name for c in calls):
        has_branch = any(isinstance(n, (ast.If, ast.IfExp)) for n in ast.walk(fn))
        if not has_branch:
            found.setdefault("recursion_sin_caso_base", make("recursion_sin_caso_base"))

    # Acumulador sin valor inicial: x += ... sin asignación previa ni parámetro con ese nombre.
    assigned_plain = {t.id for n in ast.walk(fn) if isinstance(n, ast.Assign)
                      for t in n.targets if isinstance(t, ast.Name)}
    for var in _aug_targets(fn):
        if is_function and var not in assigned_plain and var not in params:
            found.setdefault("acumulador_sin_inicializar", make("acumulador_sin_inicializar", name=var))

    # Producto que empieza en 0.
    zeros = {var for var, value in _const_assign_targets(body).items()
             if isinstance(value, (int, float)) and not isinstance(value, bool) and value == 0}
    for var, op in _aug_targets(fn).items():
        if var in zeros and isinstance(op, ast.Mult):
            found.setdefault("producto_inicia_en_cero", make("producto_inicia_en_cero", name=var))

    for loop in [n for n in ast.walk(fn) if isinstance(n, (ast.For, ast.While))]:
        # Acumulador reiniciado: asignación constante y acumulación del mismo nombre dentro del ciclo.
        resets = _const_assign_targets(loop.body)
        for var in _aug_targets(loop):
            if var in resets:
                found.setdefault("acumulador_reiniciado", make("acumulador_reiniciado", name=var))

        # return dentro del ciclo: directo, o en las dos ramas de un if.
        if any(isinstance(s, ast.Return) for s in loop.body) or any(
                isinstance(s, ast.If) and _ends_with_return(s.body) and _ends_with_return(s.orelse)
                for s in loop.body):
            found.setdefault("return_en_ciclo", make("return_en_ciclo"))

        if isinstance(loop, ast.While):
            test_names = _names_in(loop.test) - {"True", "False"}
            is_literal_true = isinstance(loop.test, ast.Constant) and loop.test.value is True
            exits = any(isinstance(n, (ast.Break, ast.Return)) for n in ast.walk(loop))
            if is_literal_true and not exits:
                found.setdefault("while_sin_actualizacion", make("while_sin_actualizacion"))
            elif test_names and not (test_names & _assigned_names(loop.body)) and not exits:
                found.setdefault("while_sin_actualizacion", make("while_sin_actualizacion"))

        # range(..., n) cuando el enunciado pide llegar hasta n inclusive.
        if isinstance(loop, ast.For) and isinstance(loop.iter, ast.Call) \
                and isinstance(loop.iter.func, ast.Name) and loop.iter.func.id == "range" \
                and loop.iter.args and _wants_inclusive_end(exercise):
            stop = loop.iter.args[0] if len(loop.iter.args) == 1 else loop.iter.args[1]
            if isinstance(stop, ast.Name) and stop.id in params:
                found.setdefault("rango_sin_incluir_final", make("rango_sin_incluir_final"))


def detect(message: str, exercise: Exercise | None = None) -> list[Misconception]:
    """Errores conceptuales probables en el mensaje (código y/o texto del error), sin duplicados."""
    found: dict[str, Misconception] = {}
    code = extract_code(message)

    for line in code.splitlines():
        if _ASSIGN_IN_COND.match(line):
            found.setdefault("asignacion_en_condicion", make("asignacion_en_condicion"))
            break

    if code.strip():
        try:
            tree = ast.parse(code)
        except SyntaxError:
            tree = None
        if tree is not None:
            functions = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
            for fn in functions:
                _check_scope(fn, fn.name, {a.arg for a in fn.args.args}, fn.body, True, exercise, found)
            if not functions:   # código suelto: se revisan solo las reglas que no dependen de la función
                _check_scope(tree, "", set(), tree.body, False, exercise, found)

    text = _normalize(message)
    for pattern, tag in _ERROR_TEXT:
        if pattern.search(text):
            found.setdefault(tag, make(tag))

    return list(found.values())
