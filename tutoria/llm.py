"""Cliente de modelo de lenguaje intercambiable (API comercial o modelo abierto vía Ollama)."""
from __future__ import annotations

import os
from pathlib import Path
import re
import time
from typing import Protocol

import requests


def _load_env_file() -> None:
    """Carga variables desde .env si existe sin sobrescribir variables ya exportadas."""
    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parent.parent / ".env",
    ]
    for env_path in candidates:
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            if key and key not in os.environ:
                os.environ[key] = val
        break


class LLMClient(Protocol):
    def complete(self, system: str, messages: list[dict], temperature: float = 0.3) -> str: ...


_CANNED = {
    0: "Antes de ayudarte, cuéntame: ¿qué intentaste hasta ahora, qué esperabas que ocurriera al ejecutarlo "
       "y dónde crees que está el problema?",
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
    """Cualquier servidor con API compatible con /v1/chat/completions (Ollama, OpenAI, vLLM, Groq, etc.)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 60.0,
        max_retries: int = 6,
        retry_backoff: float = 5.0,
        min_delay: float = 2.5,
        user_agent: str = "TutorIA/1.0",
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        self.min_delay = min_delay
        self.user_agent = user_agent
        self._last_request_at = 0.0

    def _wait_for_min_delay(self) -> None:
        if self.min_delay > 0 and self._last_request_at > 0:
            elapsed = time.monotonic() - self._last_request_at
            if elapsed < self.min_delay:
                time.sleep(self.min_delay - elapsed)

    def _retry_wait_seconds(self, response: requests.Response, attempt: int) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(2.0, float(retry_after))
            except ValueError:
                pass
        return self.retry_backoff * (2 ** attempt)

    def complete(self, system: str, messages: list[dict], temperature: float = 0.3) -> str:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": self.user_agent,
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "temperature": temperature,
        }

        for attempt in range(self.max_retries + 1):
            self._wait_for_min_delay()
            self._last_request_at = time.monotonic()
            r = requests.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            if r.status_code == 429 and attempt < self.max_retries:
                time.sleep(self._retry_wait_seconds(r, attempt))
                continue
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

        r.raise_for_status()
        return ""


def build_llm_from_env() -> LLMClient:
    """TUTORIA_LLM = mock (por defecto) | openai_compat.

    Ollama local:  TUTORIA_LLM=openai_compat TUTORIA_LLM_BASE_URL=http://localhost:11434/v1 TUTORIA_LLM_MODEL=llama3.1
    """
    _load_env_file()
    kind = os.getenv("TUTORIA_LLM", "mock").lower()
    if kind == "mock":
        return MockLLM()
    if kind == "openai_compat":
        return OpenAICompatLLM(
            base_url=os.environ["TUTORIA_LLM_BASE_URL"],
            model=os.environ["TUTORIA_LLM_MODEL"],
            api_key=os.getenv("TUTORIA_LLM_API_KEY", ""),
            max_retries=int(os.getenv("TUTORIA_LLM_MAX_RETRIES", "6")),
            retry_backoff=float(os.getenv("TUTORIA_LLM_RETRY_BACKOFF", "5.0")),
            min_delay=float(os.getenv("TUTORIA_LLM_MIN_DELAY", "2.5")),
        )
    raise ValueError(f"TUTORIA_LLM desconocido: {kind!r}")