from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum


class Intent(str, Enum):
    SOLUCION = "solicitud_solucion"
    CONCEPTUAL = "duda_conceptual"
    DEPURACION = "depuracion"
    CIERRE = "cierre"            # el estudiante dice que ya resolvió el ejercicio
    REFLEXION = "reflexion"      # respuesta del estudiante a las preguntas de cierre (no la asigna el clasificador)
    OTRA = "otra"


class Level(IntEnum):
    """Escalera de pistas (Tabla 3 de la propuesta)."""

    N0 = 0  # Diagnóstico
    N1 = 1  # Conceptual
    N2 = 2  # Localización
    N3 = 3  # Estructura

    @property
    def label(self) -> str:
        return {0: "N0 · Diagnóstico", 1: "N1 · Conceptual", 2: "N2 · Localización", 3: "N3 · Estructura"}[int(self)]


@dataclass
class Decision:
    intent: Intent
    level: Level | None          # None cuando no se llama al modelo (intención "otra")
    counts_as_attempt: bool
    suggest_teacher: bool = False


@dataclass
class Exercise:
    id: str
    title: str
    statement: str
    reference_solutions: list[str]
    concepts: list[str] = field(default_factory=list)


@dataclass
class TutorReply:
    reply: str
    intent: str
    level: str | None
    sources: list[str] = field(default_factory=list)
    suggest_teacher: bool = False
    regenerations: int = 0
    used_template: bool = False
    misconceptions: list[dict] = field(default_factory=list)   # errores conceptuales detectados en el código
    explanation: str = ""
