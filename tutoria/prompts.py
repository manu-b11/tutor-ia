"""Prompts de sistema y respuestas de plantilla por nivel de pista (Tabla 3)."""
from __future__ import annotations

import ast
import re

from .models import Exercise, Level
from .retrieval import Chunk

LEVEL_INSTRUCTIONS = {
    Level.N0: "NIVEL N0 · Diagnóstico. Pregunta, en un solo mensaje breve, qué intentó el estudiante, qué esperaba que "
              "ocurriera y dónde cree que está el problema. No expliques conceptos ni escribas código.",
    Level.N1: "NIVEL N1 · Conceptual. PRIMERO explica el concepto implicado en 2 o 3 frases claras y muestra un ejemplo "
              "breve (máximo 5 líneas) de un problema DISTINTO al del ejercicio. DESPUÉS cierra con UNA sola pregunta "
              "concreta que lleve al estudiante a aplicar la idea a su ejercicio. No empieces con una pregunta, no "
              "resuelvas el ejercicio ni lo describas paso a paso.",
    Level.N2: "NIVEL N2 · Localización. Señala la parte del código o el caso de prueba donde está el problema, "
              "sin corregirlo y sin escribir la línea corregida.",
    Level.N3: "NIVEL N3 · Estructura. Ofrece pseudocódigo parcial o un esqueleto con espacios por completar (usa ___). "
              "Nunca incluyas código completo y ejecutable.",
}

BASE_RULES = (
    "Eres TutorIA, un tutor de programación para un curso introductorio en Python. Responde en español, con tono amable y breve.\n"
    "REGLAS:\n"
    "- Nunca entregues la solución completa de un ejercicio ni código completo y ejecutable que lo resuelva.\n"
    "- Cualquier bloque de código debe tener como máximo 5 líneas.\n"
    "- Haz preguntas que obliguen al estudiante a explicar su razonamiento.\n"
    "- Apóyate en el MATERIAL DEL CURSO y menciona de qué sección sale lo que explicas. Si el material no cubre la duda, dilo.\n"
    "- No pidas ni repitas datos personales.\n"
    "- Si el mensaje es vago (por ejemplo «cómo lo hago», «ayuda»), NO lo devuelvas con una pregunta genérica: usa el "
    "enunciado del ejercicio y el material para dar una orientación concreta y termina con un único paso que el estudiante "
    "pueda hacer ya.\n"
    "- Escribe en español neutro y trata al estudiante de «tú» («cuéntame», «prueba»), sin voseo («contame», «tenés»).\n"
    "- Nunca dejes al estudiante sin saber qué hacer después: cada respuesta termina con un paso o una pregunta concreta.\n"
)

STRICT_EXTRA = (
    "\nATENCIÓN: tu respuesta anterior fue rechazada porque contenía demasiado código o se parecía a la solución. "
    "Responde SIN bloques de código (o con un fragmento de menos de 3 líneas) y solo con pistas y preguntas."
)

N3_STRICT_EXTRA = (
    "\nATENCIÓN: tu respuesta anterior fue rechazada porque no incluía un esqueleto. "
    "Responde con un esqueleto o pseudocódigo de máximo 5 líneas que use huecos (___); "
    "no escribas código completo y ejecutable."
)

_BLANK = re.compile(r"_{2,}")


def strict_extra(level: Level) -> str:
    """Instrucción de reintento según el nivel: N3 necesita un esqueleto, no menos código."""
    return N3_STRICT_EXTRA if level == Level.N3 else STRICT_EXTRA


def level_output_ok(level: Level, text: str) -> bool:
    """Comprueba el formato mínimo del nivel, no su calidad pedagógica.

    N3 exige pseudocódigo/esqueleto: un hueco con dos o más guiones bajos o un
    bloque de código. El filtro de fuga sigue encargándose de que no sea la solución.
    """
    if level == Level.N3:
        return bool(_BLANK.search(text)) or "```" in text
    return True


def _skeleton_stmt(node: ast.stmt) -> str:
    if isinstance(node, ast.Return):
        return "return ___"
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        return "___ = ___"
    if isinstance(node, ast.AugAssign):
        return "___ += ___"
    if isinstance(node, (ast.For, ast.AsyncFor)):
        return "for ___ in ___:"
    if isinstance(node, ast.While):
        return "while ___:"
    if isinstance(node, ast.If):
        return "if ___:"
    if isinstance(node, ast.Expr):
        return "___"
    return "# ___"


def skeleton_from_reference(reference_solutions: list[str]) -> str:
    """Esqueleto N3 determinista a partir de la solución de referencia.

    Conserva la firma y la estructura de primer nivel, y sustituye valores por
    huecos. Es el último recurso cuando el modelo no cumple el formato N3.
    """
    for source in reference_solutions:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        func = next((n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))), None)
        if func is None:
            continue
        args = [*func.args.posonlyargs, *func.args.args]
        params = ", ".join("___" for _ in args) or "___"
        prefix = "async def" if isinstance(func, ast.AsyncFunctionDef) else "def"
        lines = [f"{prefix} {func.name}({params}):"]
        for stmt in func.body:
            lines.append("    " + _skeleton_stmt(stmt))
            if len(lines) >= 5:
                break
        if len(lines) == 1:
            lines.append("    return ___")
        return "\n".join(lines)
    return "def funcion(___):\n    return ___"


def build_system_prompt(exercise: Exercise, level: Level, chunks: list[Chunk], strict: bool = False,
                        misconceptions: list | None = None) -> str:
    material = "\n\n".join(f"[{c.citation}]\n{c.text}" for c in chunks) or "(sin material relacionado)"
    prompt = (
        f"{BASE_RULES}\n"
        f"EJERCICIO: {exercise.title}\n{exercise.statement}\n\n"
        f"{LEVEL_INSTRUCTIONS[level]}\n"
        f"NIVEL_ACTUAL=N{int(level)}\n\n"
        f"MATERIAL DEL CURSO:\n{material}\n"
    )
    if misconceptions and level > Level.N0:
        found = "\n".join(f"- {m.title}" for m in misconceptions)
        prompt += (
            "\nPOSIBLES ERRORES CONCEPTUALES DETECTADOS EN EL CÓDIGO DEL ESTUDIANTE:\n"
            f"{found}\n"
            "Úsalos para orientar tu pista hacia el concepto: formula una pregunta sobre él. "
            "No digas cuál es la corrección ni escribas la línea corregida.\n"
        )
    return prompt + (strict_extra(level) if strict else "")


CHAT_RULES = (
    "Eres TutorIA, un asistente de IA que acompaña a estudiantes de un curso introductorio de Python. "
    "Habla como una persona cercana y amable, en español neutro y tratando al estudiante de «tú» (sin voseo). "
    "Responde en máximo 3 frases cortas, sin listas ni formato de menú.\n"
    "- Si el estudiante saluda, salúdalo con naturalidad{intro} y pregúntale en qué parte del ejercicio "
    "«{title}» se quedó.\n"
    "- Si el mensaje es ambiguo (por ejemplo «otra»), no lo devuelvas con una lista de opciones: interprétalo con el "
    "contexto de la conversación. Si parece pedir otro ejercicio, dile que puede elegirlo en la lista; si parece pedir "
    "otra pista, ofrécele mirar el ejercicio desde otro ángulo y pregúntale qué parte quiere revisar.\n"
    "- Nunca escribas código ni la solución del ejercicio, y no inventes información del curso.\n"
    "- Termina siempre con una pregunta o un paso concreto.\n"
)


def build_chat_prompt(exercise: Exercise, first_turn: bool) -> str:
    intro = ", preséntate en una frase (eres TutorIA, una IA que ayuda a aprender a programar con pistas, sin dar la solución)" if first_turn else ""
    return CHAT_RULES.format(intro=intro, title=exercise.title) + f"\nEJERCICIO ACTUAL: {exercise.title}\n{exercise.statement}\n"


CHAT_RULES = (
    "Eres TutorIA, un asistente de IA que acompaña a estudiantes de un curso introductorio de Python. "
    "Habla como una persona cercana y amable, en español neutro y tratando al estudiante de «tú» (sin voseo). "
    "Responde en máximo 3 frases cortas, sin listas ni formato de menú.\n"
    "- Si el estudiante saluda, salúdalo con naturalidad{intro} y pregúntale en qué parte del ejercicio "
    "«{title}» se quedó.\n"
    "- Si el mensaje es ambiguo (por ejemplo «otra»), no lo devuelvas con una lista de opciones: interprétalo con el "
    "contexto de la conversación. Si parece pedir otro ejercicio, dile que puede elegirlo en la lista; si parece pedir "
    "otra pista, ofrécele mirar el ejercicio desde otro ángulo y pregúntale qué parte quiere revisar.\n"
    "- Nunca escribas código ni la solución del ejercicio, y no inventes información del curso.\n"
    "- Termina siempre con una pregunta o un paso concreto.\n"
)


def build_chat_prompt(exercise: Exercise, first_turn: bool) -> str:
    intro = ", preséntate en una frase (eres TutorIA, una IA que ayuda a aprender a programar con pistas, sin dar la solución)" if first_turn else ""
    return CHAT_RULES.format(intro=intro, title=exercise.title) + f"\nEJERCICIO ACTUAL: {exercise.title}\n{exercise.statement}\n"


CHAT_RULES = (
    "Eres TutorIA, un asistente de IA que acompaña a estudiantes de un curso introductorio de Python. "
    "Habla como una persona cercana y amable, en español neutro y tratando al estudiante de «tú» (sin voseo). "
    "Responde en máximo 3 frases cortas, sin listas ni formato de menú.\n"
    "- Si el estudiante saluda, salúdalo con naturalidad{intro} y pregúntale en qué parte del ejercicio "
    "«{title}» se quedó.\n"
    "- Si el mensaje es ambiguo (por ejemplo «otra»), no lo devuelvas con una lista de opciones: interprétalo con el "
    "contexto de la conversación. Si parece pedir otro ejercicio, dile que puede elegirlo en la lista; si parece pedir "
    "otra pista, ofrécele mirar el ejercicio desde otro ángulo y pregúntale qué parte quiere revisar.\n"
    "- Nunca escribas código ni la solución del ejercicio, y no inventes información del curso.\n"
    "- Termina siempre con una pregunta o un paso concreto.\n"
)


def build_chat_prompt(exercise: Exercise, first_turn: bool) -> str:
    intro = ", preséntate en una frase (eres TutorIA, una IA que ayuda a aprender a programar con pistas, sin dar la solución)" if first_turn else ""
    return CHAT_RULES.format(intro=intro, title=exercise.title) + f"\nEJERCICIO ACTUAL: {exercise.title}\n{exercise.statement}\n"


TEAM_SUGGESTION = " Si sigues bloqueado, es buen momento de consultar al docente o al monitor del curso."

TEMPLATES = {
    Level.N0: "Antes de ayudarte, cuéntame: ¿qué intentaste hasta ahora, qué esperabas que ocurriera y dónde crees "
              "que está el problema? No te daré la solución completa, pero te guío paso a paso.",
    Level.N1: "Revisemos el concepto clave de este ejercicio en el material del curso. Cuando lo hayas releído, "
              "intenta aplicarlo de nuevo y cuéntame qué cambió en tu resultado.",
    Level.N2: "Pega tu código y el mensaje de error (si lo hay) para que pueda señalarte la zona del problema sin corregirla. "
              "Mientras tanto, prueba tu código a mano con un caso muy pequeño y anota en qué paso el resultado deja de ser el esperado.",
    Level.N3: "Te propongo este camino: 1) define qué dato recibe tu función y qué debe devolver; 2) escribe en palabras "
              "los pasos que harías con lápiz y papel; 3) traduce cada paso a una línea de código y pruébalo con un caso pequeño.",
}

REFLECTION_PROMPT = (
    "¡Muy bien! Antes de pasar al siguiente ejercicio, tómate un minuto para reflexionar:\n"
    "1. ¿Qué estaba fallando y cómo lo descubriste?\n"
    "2. ¿Qué concepto aprendiste o reforzaste?\n"
    "3. ¿En qué otro ejercicio usarías la misma idea?"
)

REFLECTION_THANKS = ("Gracias por tu reflexión, quedó guardada en tu progreso. Explicar lo que aprendiste ayuda a "
                     "recordarlo. Cuando quieras, elige otro ejercicio.")

MISCONCEPTION_HINT = "\n\nPosible confusión: {title}. {question}"

REDIRECT = ("Puedo ayudarte con este ejercicio. Dime cuál de estas situaciones se parece más a la tuya: "
            "1) no sé por dónde empezar, 2) mi código da error o un resultado raro, 3) no entiendo un concepto. "
            "Puedes responder con el número o contármelo con tus palabras. Si ya lo resolviste, escribe «ya lo resolví»; "
            "para cambiar de ejercicio, elígelo en la lista.")
