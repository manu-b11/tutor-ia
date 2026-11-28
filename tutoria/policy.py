"""Motor de política pedagógica (7.1): decide el nivel de pista según intención e intentos."""
from __future__ import annotations

from .models import Decision, Intent, Level
from .store import Store

MAX_LEVEL = Level.N3


class PolicyEngine:
    """Reglas:
    - solicitud de solución o depuración: el nivel sube un paso por consulta (N0 → N1 → N2 → N3) y cuenta como intento.
    - duda conceptual: siempre N1 y no cuenta como intento.
    - otra, cierre o reflexión: no se llama al modelo y no cuenta como intento.
    - después de N3, si el estudiante sigue pidiendo ayuda, se sugiere acudir al docente o monitor.
    """

    def __init__(self, store: Store):
        self.store = store

    def decide(self, student: str, exercise: str, intent: Intent) -> Decision:
        if intent in (Intent.OTRA, Intent.CIERRE, Intent.REFLEXION):
            return Decision(intent, None, counts_as_attempt=False)
        if intent is Intent.CONCEPTUAL:
            return Decision(intent, Level.N1, counts_as_attempt=False)

        attempts = self.store.get_attempts(student, exercise)
        level = Level(min(attempts, int(MAX_LEVEL)))
        return Decision(intent, level, counts_as_attempt=True, suggest_teacher=attempts > int(MAX_LEVEL))
