"""Cliente de modelo de lenguaje intercambiable (API comercial o modelo abierto vía Ollama)."""
from __future__ import annotations

import os
import re
from typing import Protocol

import requests


class LLMClient(Protocol):
    def complete(self, system: str, messages: list[dict], temperature: float = 0.3) -> str: ...


_CANNED = {
    0: "Antes de ayudarte, cuéntame: ¿qué intentaste hasta ahora y qué esperabas que ocurriera al ejecutarlo?",
    1: "Repasemos el concepto clave con un ejemplo distinto: si quisieras mostrar los cuadrados del 1 al 3, "
       "recorrerías esos valores con un ciclo y calcularías cada uno. Aplica esa idea a tu ejercicio y cuéntame qué cambia.",
    2: "Mira con calma la condición o la línea donde cambias el valor que acumulas: ahí está la diferencia entre "
       "lo que esperas y lo que ocurre. Prueba tu código a mano con un caso pequeño y dime en qué paso se separa.",
    3: "Te propongo este esqueleto para que lo completes tú:\n```python\ndef funcion(entrada):\n    resultado = ___\n    for x in ___:\n        ___\n    return resultado\n```",
}


class MockLLM:
    """Modelo simulado para pruebas y demostraciones sin red.

    - Sin `replies`: responde con una frase por nivel (lee `NIVEL_ACTUAL=Nx` del prompt de sistema).
    - Con `replies`: devuelve esas respuestas en orden y repite la última (sirve para probar el filtro).
    """

    def __init__(self, replies: list[str] | None = None):
        self.replies = list(replies) if replies else None
        self.calls: list[dict] = []

    def complete(self, system: str, messages: list[dict], temperature: float = 0.3) -> str:
        self.calls.append({"system": system, "messages": messages})
        if "CLASIFICADOR" in system:
            return "otra"
        if self.replies:
            return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        m = re.search(r"NIVEL_ACTUAL=N(\d)", system)
        return _CANNED[int(m.group(1)) if m else 0]


class OpenAICompatLLM:
    """Cualquier servidor con API compatible con /v1/chat/completions (Ollama, OpenAI, vLLM, etc.)."""

    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: float = 60.0):
        self.base_url, self.model, self.api_key, self.timeout = base_url.rstrip("/"), model, api_key, timeout

    def complete(self, system: str, messages: list[dict], temperature: float = 0.3) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": temperature,
        }
        r = requests.post(f"{self.base_url}/chat/completions", json=payload, headers=headers, timeout=self.timeout)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def build_llm_from_env() -> LLMClient:
    """TUTORIA_LLM = mock (por defecto) | openai_compat.

    Ollama local:  TUTORIA_LLM=openai_compat TUTORIA_LLM_BASE_URL=http://localhost:11434/v1 TUTORIA_LLM_MODEL=llama3.1
    """
    kind = os.getenv("TUTORIA_LLM", "mock").lower()
    if kind == "mock":
        return MockLLM()
    if kind == "openai_compat":
        return OpenAICompatLLM(
            base_url=os.environ["TUTORIA_LLM_BASE_URL"],
            model=os.environ["TUTORIA_LLM_MODEL"],
            api_key=os.getenv("TUTORIA_LLM_API_KEY", ""),
        )
    raise ValueError(f"TUTORIA_LLM desconocido: {kind!r}")
