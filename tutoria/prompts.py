"""Prompts de sistema y respuestas de plantilla por nivel de pista (Tabla 3)."""
from __future__ import annotations

from .models import Exercise, Level
from .retrieval import Chunk

LEVEL_INSTRUCTIONS = {
    Level.N0: "NIVEL N0 · Diagnóstico. Haz UNA pregunta que averigüe qué intentó el estudiante y qué esperaba que ocurriera. "
              "No expliques conceptos ni escribas código.",
    Level.N1: "NIVEL N1 · Conceptual. Explica el concepto implicado con un ejemplo breve y DISTINTO al del ejercicio. "
              "No resuelvas el ejercicio ni lo menciones paso a paso.",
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
)

STRICT_EXTRA = (
    "\nATENCIÓN: tu respuesta anterior fue rechazada porque contenía demasiado código o se parecía a la solución. "
    "Responde SIN bloques de código (o con un fragmento de menos de 3 líneas) y solo con pistas y preguntas."
)


def build_system_prompt(exercise: Exercise, level: Level, chunks: list[Chunk], strict: bool = False) -> str:
    material = "\n\n".join(f"[{c.citation}]\n{c.text}" for c in chunks) or "(sin material relacionado)"
    prompt = (
        f"{BASE_RULES}\n"
        f"EJERCICIO: {exercise.title}\n{exercise.statement}\n\n"
        f"{LEVEL_INSTRUCTIONS[level]}\n"
        f"NIVEL_ACTUAL=N{int(level)}\n\n"
        f"MATERIAL DEL CURSO:\n{material}\n"
    )
    return prompt + (STRICT_EXTRA if strict else "")


TEAM_SUGGESTION = " Si sigues bloqueado, es buen momento de consultar al docente o al monitor del curso."

TEMPLATES = {
    Level.N0: "Antes de ayudarte, cuéntame: ¿qué intentaste hasta ahora y qué esperabas que ocurriera? "
              "No te daré la solución completa, pero te guío paso a paso.",
    Level.N1: "Revisemos el concepto clave de este ejercicio en el material del curso. Cuando lo hayas releído, "
              "intenta aplicarlo de nuevo y cuéntame qué cambió en tu resultado.",
    Level.N2: "Pega tu código y el mensaje de error (si lo hay) para que pueda señalarte la zona del problema sin corregirla. "
              "Mientras tanto, prueba tu código a mano con un caso muy pequeño y anota en qué paso el resultado deja de ser el esperado.",
    Level.N3: "Te propongo este camino: 1) define qué dato recibe tu función y qué debe devolver; 2) escribe en palabras "
              "los pasos que harías con lápiz y papel; 3) traduce cada paso a una línea de código y pruébalo con un caso pequeño.",
}

REDIRECT = ("No estoy seguro de qué necesitas. ¿Es una duda sobre un concepto, un error en tu código o quieres revisar un paso "
            "de tu razonamiento? Cuéntame qué intentaste y vemos.")
