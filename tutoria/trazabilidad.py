from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import __version__
from . import concepts as _concepts
from . import guard as _guard
from . import intent as _intent
from . import misconceptions as _misc
from . import policy as _policy
from . import prompts as _prompts
from .models import Exercise, Intent, Level

LLM_ERROR_NOTE = ("\n\nTuve un problema técnico al consultar el modelo; este intento no cuenta "
                  "y puedes volver a intentarlo.")
EXPLAIN_CLOSURE = "Indicaste que terminaste el ejercicio, así que abrí la reflexión de cierre."
EXPLAIN_REFLECTION = "Registré tu reflexión; no se evalúa como solución ni cuenta como intento."
EXPLAIN_REDIRECT = ("No pude identificar si era una duda, un error o una solicitud de ayuda, "
                    "así que te pedí más contexto.")
EXPLAIN_GATE = "Antes de subir de nivel te pedí explicar tu razonamiento; puedes omitirlo indicando la razón."

_GROUPS = {
    "prompts": (_prompts,),
    "rules": (_intent, _policy, _guard),
    "taxonomy": (_misc,),
    "graph": (_concepts,),
}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:10]


def build_versions(exercises_path) -> dict[str, str]:
    versions = {"app": __version__}
    for name, modules in _GROUPS.items():
        versions[name] = _digest(b"".join(Path(m.__file__).read_bytes() for m in modules))
    try:
        versions["exercises"] = _digest(Path(exercises_path).read_bytes())
    except OSError:
        versions["exercises"] = "n/a"
    return versions


def exercise_hash(exercise: Exercise) -> str:
    payload = [exercise.title, exercise.statement, exercise.reference_solutions, exercise.concepts]
    return _digest(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def explain(intent: Intent, level: Level | None, attempts: int, misconceptions: list, regenerations: int,
            used_template: bool, llm_error: bool, context: str | None, has_sources: bool) -> str:
    label = level.label if level is not None else ""
    if context == "hipotesis":
        parts = [f"Tu reflexión incluyó una hipótesis útil, así que la comenté primero en {label}; "
                 "la siguiente pista llegará en tu próxima solicitud."]
    elif context == "omitida":
        parts = [f"Omitiste la reflexión (razón registrada) y continué con {label}."]
    elif context == "pre":
        parts = [f"Registré tu reflexión previa y continué con {label}."]
    elif context == "gate":
        parts = [EXPLAIN_GATE]
    elif context == "cierre" or intent is Intent.CIERRE:
        parts = [EXPLAIN_CLOSURE]
    elif context == "reflexion" or intent is Intent.REFLEXION:
        parts = [EXPLAIN_REFLECTION]
    elif intent is Intent.OTRA:
        parts = [EXPLAIN_REDIRECT]
    elif intent is Intent.CONCEPTUAL:
        parts = [f"Fue una duda conceptual: se responde siempre en {label}."]
    else:
        parts = [f"Llevabas {attempts} intento(s) en este ejercicio y cada solicitud sube un paso, "
                 f"por eso te correspondía {label}."]
    if misconceptions:
        titles = [m.title if hasattr(m, "title") else (m.get("title", "") if isinstance(m, dict) else str(m))
                  for m in misconceptions]
        parts.append("Detecté una posible confusión: " + "; ".join(titles) + ".")
    if llm_error:
        parts.append("El modelo no respondió, así que usé una plantilla y este intento no cuenta.")
    elif used_template:
        parts.append(f"El filtro rechazó {regenerations} respuesta(s) por parecerse a una solución, "
                     "así que usé una plantilla.")
    elif regenerations:
        parts.append(f"El filtro regeneró la respuesta {regenerations} "
                     f"{'vez' if regenerations == 1 else 'veces'} para no revelar la solución.")
    if has_sources:
        parts.append("Cité material del curso.")
    return " ".join(parts)
