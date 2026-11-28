from __future__ import annotations

import re
from dataclasses import dataclass

from .intent import normalize

PRE_PROMPT = (
    "Antes de darte una pista más concreta, cuéntame en pocas líneas:\n"
    "1. ¿Qué intentaste?\n"
    "2. ¿Qué esperabas que pasara?\n"
    "3. ¿Qué observaste (resultado o mensaje de error)?\n"
    "Si prefieres no hacerlo ahora, escribe «omitir» y tu razón; igual seguimos."
)

POST_PROMPT = (
    "¡Muy bien! Antes de pasar al siguiente ejercicio, tómate un minuto para reflexionar:\n"
    "1. ¿Qué cambió para que funcionara?\n"
    "2. ¿Cómo comprobarías que tu solución sirve en otro caso (otro valor o un caso límite)?\n"
    "Si prefieres no hacerlo ahora, escribe «omitir» y tu razón."
)

HYPOTHESIS_ACK = ("Gracias por explicar tu razonamiento: tu hipótesis es un buen punto de partida. "
                  "Probémosla antes de pasar a otra pista.\n\n")
THANKS = "Gracias por explicar tu razonamiento.\n\n"
SKIP_ACK = "Entendido, seguimos sin la reflexión; tu razón quedó registrada.\n\n"
POST_THANKS = "Gracias por tu reflexión, quedó guardada en tu progreso."
POST_SKIP_ACK = "Entendido, tu razón quedó registrada. Cuando quieras, elige otro ejercicio."
POST_NEXT = " Cuando quieras, elige otro ejercicio."
TRANSFER_NUDGE = (" Si puedes, cuéntame también cómo comprobarías tu solución con otro caso "
                  "(un valor distinto o un caso límite).")

NO_REASON = "sin razón indicada"

_MISSING = {
    "hypothesis": "una hipótesis (por qué crees que falla)",
    "evidence": "lo que observaste",
    "next_action": "tu siguiente paso",
}

_SKIP = re.compile(r"^\W*(omitir|omito|saltar|salto|prefiero no)\b\W*(.*)$", re.I | re.S)

_HYPOTHESIS = re.compile(
    r"\b(creo|pienso|supongo|imagino|sospecho|probablemente|quiza|quizas|tal vez|a lo mejor|puede que|"
    r"podria ser|parece que|me parece|hipotesis|porque|ya que|debido a|se debe)\b")
_EVIDENCE = re.compile(
    r"\b(observe|vi|veo|note|noto|me sale|me salio|me da|me dio|imprime|imprimio|muestra|devuelve|retorna|"
    r"resultado|obtuve|obtengo|al ejecutar|cuando ejecuto|mensaje|error|traceback|dice)\b|\d|`")
_NEXT = re.compile(
    r"\b(voy a|probare|intentare|revisare|cambiare|agregare|verificare|comprobare|siguiente paso|proximo paso|"
    r"despues|luego|probar|revisar|cambiar|comprobar|verificar|imprimir)\b")
_CHANGE = re.compile(
    r"\b(cambie|corregi|arregle|modifique|agregue|quite|movi|descubri|resolvi|el problema|faltaba|fallaba|"
    r"estaba (mal|fallando)|el error (era|estaba)|ahora)\b")
_TRANSFER = re.compile(
    r"\b(otro|otra|otros|otras) (caso|casos|ejercicio|ejercicios|ejemplo|ejemplos|valor|valores|dato|datos|"
    r"entrada|entradas|prueba|pruebas)\b|\bcasos? (limite|borde|de prueba)\b|\blista vacia\b|"
    r"\b(probaria|comprobaria|verificaria)\b")


@dataclass(frozen=True)
class PreAnalysis:
    hypothesis: bool
    evidence: bool
    next_action: bool

    @property
    def useful(self) -> bool:
        return self.hypothesis and (self.evidence or self.next_action)

    @property
    def missing(self) -> list[str]:
        return [label for key, label in _MISSING.items() if not getattr(self, key)]


@dataclass(frozen=True)
class PostAnalysis:
    change: bool
    transfer: bool


def parse_skip(text: str) -> str | None:
    match = _SKIP.match(text.strip())
    if match is None:
        return None
    return match.group(2).strip()[:300] or NO_REASON


def analyze_pre(text: str) -> PreAnalysis:
    t = normalize(text)
    return PreAnalysis(bool(_HYPOTHESIS.search(t)), bool(_EVIDENCE.search(t)), bool(_NEXT.search(t)))


def analyze_post(text: str) -> PostAnalysis:
    t = normalize(text)
    return PostAnalysis(bool(_CHANGE.search(t)), bool(_TRANSFER.search(t)))


def missing_hint(analysis: PreAnalysis) -> str:
    if not analysis.missing:
        return ""
    return "Para la próxima vez, ayuda incluir " + ", ".join(analysis.missing) + ".\n\n"
