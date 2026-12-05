"""API HTTP mínima con la biblioteca estándar (sin dependencias).

    GET  /health
    GET  /exercises
    POST /chat               {"student_id": "...", "exercise_id": "ej01", "message": "..."}
    GET  /onboarding         módulo de uso ético;  POST /onboarding {"student_id", "answers"}
    GET  /onboarding/status  ?student_id=...
    GET  /progress           ?student_id=...
    POST /auth/login         {"code": "..."} -> token de estudiante
    GET  /trace              ?student_id=... [&exercise_id=ej01] [&limit=20] [&detail=true]
    GET  /teacher/summary    [?exercise_id=ej01]   (X-Teacher-Token si hay clave)
    GET  /teacher/dashboard  (X-Teacher-Token si hay clave)
    GET  /teacher/traces     [?exercise_id=ej01] [&limit=50] [&detail=true]  (X-Teacher-Token si hay clave)

Para producción y para la interfaz web se usa `api_fastapi.py`, que expone lo mismo sobre FastAPI.
"""
from __future__ import annotations

import hmac
import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import ethics
from .access import log_access
from .auth import issue_token, verify_code, verify_token
from .factory import build_service
from .ratelimit import RateLimiter
from .service import TutorService, UnknownExercise

MAX_BODY = 20_000  # bytes; las consultas de estudiantes son cortas


def make_handler(service: TutorService):
    login_limiter = RateLimiter(service.settings.login_rate_limit)
    trace_limiter = RateLimiter(service.settings.trace_rate_limit)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: dict | list) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Teacher-Token")
            self.end_headers()

        def _teacher_ok(self) -> bool:
            expected = service.settings.teacher_token
            return not expected or hmac.compare_digest(self.headers.get("X-Teacher-Token", ""), expected)

        def _student_param(self, query: dict) -> str | None:
            value = (query.get("student_id", [""])[0] or "").strip()
            return value if 0 < len(value) <= 200 else None

        def _limit_param(self, query: dict, default: int, maximum: int) -> int:
            try:
                value = int(query.get("limit", [str(default)])[0])
            except (TypeError, ValueError):
                value = default
            return min(max(value, 1), maximum)

        def _detail_param(self, query: dict) -> bool:
            value = (query.get("detail", [""])[0] or "").strip().lower()
            return value in {"1", "true", "si", "sí", "yes", "on"}

        def _client_ip(self) -> str:
            forwarded = self.headers.get("X-Forwarded-For", "")
            if forwarded:
                return forwarded.split(",", 1)[0].strip() or "desconocido"
            return self.client_address[0] if self.client_address else "desconocido"

        def _student_identity(self, provided: str | None) -> tuple[int, str | None]:
            """Valida el Bearer si la autenticación está activa y resuelve la identidad."""
            if not service.settings.auth_required:
                return (200, provided) if provided else (400, None)
            scheme, _, token = self.headers.get("Authorization", "").partition(" ")
            claims = None
            if scheme.lower() == "bearer" and token.strip():
                claims = verify_token(token.strip(), service.settings.auth_secret)
            if not claims:
                return 401, None
            if provided and provided != claims["sub"]:
                return 403, None
            return 200, claims["sub"]

        @staticmethod
        def _identity_message(status: int) -> str:
            if status == 400:
                return "se requiere student_id"
            if status == 403:
                return "no puedes consultar datos de otro estudiante"
            return "token de estudiante inválido o vencido"

        def do_GET(self):
            url = urlparse(self.path)
            query = parse_qs(url.query)
            if url.path == "/health":
                return self._send(200, {"status": "ok"})
            if url.path == "/exercises":
                return self._send(200, [{"id": e.id, "title": e.title, "statement": e.statement}
                                        for e in service.exercises.values()])
            if url.path == "/onboarding":
                return self._send(200, {**ethics.public_content(), "required": service.settings.require_onboarding})
            if url.path == "/onboarding/status":
                student = self._student_param(query)
                if student is None:
                    return self._send(400, {"error": "se requiere student_id"})
                return self._send(200, {"completed": service.onboarding_done(student),
                                        "required": service.settings.require_onboarding})
            if url.path == "/progress":
                status, student = self._student_identity(self._student_param(query))
                if status != 200:
                    log_access("/progress", status)
                    return self._send(status, {"error": self._identity_message(status)})
                log_access("/progress", 200)
                return self._send(200, service.progress(student))
            if url.path == "/teacher/traces":
                if not self._teacher_ok():
                    log_access("/teacher/traces", 401)
                    return self._send(401, {"error": "clave del docente inválida o ausente"})
                ex = query.get("exercise_id", [None])[0]
                log_access("/teacher/traces", 200)
                return self._send(200, service.teacher_traces(
                    ex, self._limit_param(query, 50, 200), detail=self._detail_param(query)))
            if url.path == "/trace":
                if not trace_limiter.allow(self._client_ip()):
                    log_access("/trace", 429)
                    return self._send(429, {"error": "demasiadas solicitudes; espera un minuto"})
                status, student = self._student_identity(self._student_param(query))
                if status != 200:
                    log_access("/trace", status)
                    return self._send(status, {"error": self._identity_message(status)})
                ex = query.get("exercise_id", [None])[0]
                log_access("/trace", 200)
                return self._send(200, service.traces(
                    student, ex, self._limit_param(query, 20, 100), detail=self._detail_param(query)))
            if url.path in ("/teacher/summary", "/teacher/dashboard"):
                if not self._teacher_ok():
                    return self._send(401, {"error": "clave del docente inválida o ausente"})
                if url.path == "/teacher/dashboard":
                    return self._send(200, service.dashboard())
                ex = query.get("exercise_id", [None])[0]
                return self._send(200, service.store.summary(ex))
            self._send(404, {"error": "ruta no encontrada"})

        def _read_json(self):
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > MAX_BODY:
                raise ValueError("cuerpo vacío o demasiado grande")
            return json.loads(self.rfile.read(length))

        def do_POST(self):
            path = urlparse(self.path).path
            if path == "/auth/login":
                if not login_limiter.allow(self._client_ip()):
                    log_access("/auth/login", 429)
                    return self._send(429, {"error": "demasiados intentos de acceso; espera un minuto"})
                try:
                    data = self._read_json()
                    code = data["code"]
                    if not isinstance(code, str):
                        raise ValueError
                except (json.JSONDecodeError, KeyError, ValueError, TypeError):
                    log_access("/auth/login", 400)
                    return self._send(400, {"error": "se requiere code (texto)"})
                student = verify_code(code, service.settings.auth_secret)
                if not student:
                    log_access("/auth/login", 401)
                    return self._send(401, {"error": "código inválido"})
                log_access("/auth/login", 200)
                return self._send(200, {
                    "token": issue_token(student, service.settings.auth_secret,
                                         service.settings.token_ttl_hours),
                    "token_type": "bearer",
                    "student_id": student,
                    "expires_in": service.settings.token_ttl_hours * 3600,
                })
            if path == "/onboarding":
                try:
                    data = self._read_json()
                    student, answers = data["student_id"], data["answers"]
                    if not (isinstance(student, str) and student.strip() and isinstance(answers, dict)):
                        raise ValueError
                    answers = {str(k): int(v) for k, v in answers.items()}
                except (json.JSONDecodeError, KeyError, ValueError, TypeError):
                    return self._send(400, {"error": "se requieren student_id (texto) y answers (objeto)"})
                return self._send(200, service.complete_onboarding(student, answers))
            if path != "/chat":
                return self._send(404, {"error": "ruta no encontrada"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length <= 0 or length > MAX_BODY:
                    return self._send(400, {"error": "cuerpo vacío o demasiado grande"})
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError
                student = data.get("student_id")
                exercise, message = data["exercise_id"], data["message"]
                if not all(isinstance(v, str) and v.strip() for v in (exercise, message)):
                    raise ValueError
                if student is not None and not (isinstance(student, str) and student.strip()):
                    raise ValueError
            except (json.JSONDecodeError, KeyError, ValueError, TypeError):
                return self._send(400, {"error": "se requieren exercise_id y message (texto)"})
            status, identity = self._student_identity(student)
            if status != 200:
                log_access("/chat", status)
                return self._send(status, {"error": self._identity_message(status)})
            if service.settings.require_onboarding and not service.onboarding_done(identity):
                log_access("/chat", 403)
                return self._send(403, {"error": "Antes de usar TutorIA completa el módulo de uso responsable.",
                                        "code": "onboarding_required"})
            try:
                reply = service.handle(identity, exercise, message)
            except UnknownExercise:
                log_access("/chat", 404)
                return self._send(404, {"error": f"ejercicio desconocido: {exercise}"})
            except Exception:
                log_access("/chat", 500)
                return self._send(500, {"error": "error interno"})
            log_access("/chat", 200)
            self._send(200, asdict(reply))

        def log_message(self, fmt, *args):  # silenciar el log por defecto
            pass

    return Handler


def create_server(service: TutorService, host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(service))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Servidor de TutorIA")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    server = create_server(build_service(), args.host, args.port)
    print(f"TutorIA escuchando en http://{args.host}:{args.port}  (Ctrl+C para salir)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
