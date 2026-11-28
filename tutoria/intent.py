"""Clasificación de la intención de la consulta: reglas simples + respaldo con el modelo (7.1)."""
from __future__ import annotations

import re
import unicodedata

from .models import Intent


def normalize(text: str) -> str:
    """Minúsculas y sin tildes, para que las reglas no dependan de la ortografía."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def _compile(patterns: list[str]) -> list[re.Pattern]:
    return [re.compile(p) for p in patterns]


_SOLUTION = _compile([
    r"\bdame (el|la|un|una|tu)?\s*(codigo|solucion|respuesta|programa|funcion|ejercicio)",
    r"\b(pasame|mandame|enviame|muestrame) (el|la|un|una)?\s*(codigo|solucion|respuesta|programa|funcion)",
    r"\bresuelv(e|eme|elo|ela)\b",
    r"\bhaz(me|lo|la)?\b.*\b(ejercicio|tarea|taller|codigo|programa|funcion)\b",
    r"\b(escribe|escribeme|programa|programame|codifica|codificame)\b.*\b(codigo|funcion|programa|ejercicio|solucion)",
    r"\b(necesito|quiero) (la|el) (solucion|respuesta|codigo)\b",
    r"\b(solucion|codigo|respuesta) completa?o?\b",
    r"\bcual es la (solucion|respuesta)\b",
    r"\bhazlo por mi\b",
])

_DEBUG_WORDS = _compile([
    r"\berror(es)?\b", r"\btraceback\b", r"\bexcepcion\b", r"\bno funciona\b", r"\bno me funciona\b",
    r"\bfalla\b", r"\bno corre\b", r"\bno compila\b", r"\bbug\b", r"\bme sale\b", r"\bme da\b.*\b(error|resultado)",
    r"\b(syntax|indentation|name|type|value|zerodivision|index|key)error\b",
    r"\bresultado (incorrecto|equivocado|raro)\b", r"\bno imprime\b",
])

_CODE_HINT = _compile([
    r"```",
    r"(?m)^\s*(def|for|while|if|elif|else|return|import|class)\b.*:?\s*$",
    r"(?m)^\s*print\(",
])

_CONCEPT = _compile([
    r"\bque (es|son|significa|hace|hacen)\b",
    r"\bcomo (funciona|funcionan|se usa|se usan|se declara|se hace)\b",
    r"\bpara que sirve(n)?\b",
    r"\bdiferencia entre\b",
    r"\bexplic(a|ame|ar)\b",
    r"\bconcepto\b",
    r"\bpor que\b",
    r"\bno entiendo (que|como|el concepto)\b",
    r"\bcomo (lo |la )?(hago|resuelvo|empiezo|escribo|programo|planteo)\b",
    r"\bpor donde (empiezo|comienzo|arranco)\b",
    r"\bno se (como|por donde|que hacer)\b",
])

# El estudiante avisa que ya resolvió el ejercicio: se abre la reflexión de cierre.
_CLOSURE = _compile([
    r"\bya (me |le )?(funciono|funciona|corrio|corre|salio|quedo)\b",
    r"\bya (me )?(da|dio|sale) (bien|correcto|el resultado correcto)\b",
    r"\bya (lo |la )?(resolvi|logre|solucione|termine|entendi y lo hice)\b",
    r"\blo (logre|resolvi|solucione)\b",
    r"\bya (esta|quedo) (listo|resuelto|bien)\b",
    r"\b(me salio|funciono)\b.*\bgracias\b",
    r"\bya pase (todas )?las pruebas\b",
])

LABELS = {i.value: i for i in Intent if i is not Intent.REFLEXION}

CLASSIFIER_SYSTEM = (
    "CLASIFICADOR. Clasifica el mensaje de un estudiante de programación en UNA de estas etiquetas: "
    "solicitud_solucion (pide el código o la respuesta completa), duda_conceptual (pregunta qué es o cómo funciona algo), "
    "depuracion (tiene código o un error que no entiende), otra (cualquier otra cosa). "
    "Responde únicamente con la etiqueta, sin explicación."
)


def classify_by_rules(text: str) -> Intent | None:
    t = normalize(text)
    if any(p.search(t) for p in _SOLUTION):
        return Intent.SOLUCION
    if any(p.search(text) for p in _CODE_HINT) or any(p.search(t) for p in _DEBUG_WORDS):
        return Intent.DEPURACION
    if any(p.search(t) for p in _CLOSURE):
        return Intent.CIERRE
    if any(p.search(t) for p in _CONCEPT):
        return Intent.CONCEPTUAL
    return None


def classify(text: str, llm=None) -> Intent:
    """Reglas primero; si no deciden, el modelo clasifica; si falla, 'otra'."""
    by_rules = classify_by_rules(text)
    if by_rules is not None:
        return by_rules
    if llm is None:
        return Intent.OTRA
    try:
        answer = llm.complete(CLASSIFIER_SYSTEM, [{"role": "user", "content": text}], temperature=0.0)
    except Exception:
        return Intent.OTRA
    label = normalize(answer).strip().strip(".\"' \n")
    return LABELS.get(label, Intent.OTRA)
