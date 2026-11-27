"""API HTTP mínima con la biblioteca estándar (sin dependencias).

    GET  /health
    GET  /exercises
    POST /chat             {"student_id": "...", "exercise_id": "ej01", "message": "..."}
    GET  /teacher/summary  [?exercise_id=ej01]

Para producción se puede usar `api_fastapi.py`, que expone lo mismo sobre FastAPI.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .factory import build_service
from .service import TutorService, UnknownExercise

MAX_BODY = 20_000  # bytes; las consultas de estudiantes son cortas


def make_handler(service: TutorService):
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
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/health":
                return self._send(200, {"status": "ok"})
            if url.path == "/exercises":
                return self._send(200, [{"id": e.id, "title": e.title, "statement": e.statement}
                                        for e in service.exercises.values()])
            if url.path == "/teacher/summary":
                ex = parse_qs(url.query).get("exercise_id", [None])[0]
                return self._send(200, service.store.summary(ex))
            self._send(404, {"error": "ruta no encontrada"})

        def do_POST(self):
            if urlparse(self.path).path != "/chat":
                return self._send(404, {"error": "ruta no encontrada"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length <= 0 or length > MAX_BODY:
                    return self._send(400, {"error": "cuerpo vacío o demasiado grande"})
                data = json.loads(self.rfile.read(length))
                student, exercise, message = data["student_id"], data["exercise_id"], data["message"]
                if not all(isinstance(v, str) and v.strip() for v in (student, exercise, message)):
                    raise ValueError
            except (json.JSONDecodeError, KeyError, ValueError, TypeError):
                return self._send(400, {"error": "se requieren student_id, exercise_id y message (texto)"})
            try:
                reply = service.handle(student, exercise, message)
            except UnknownExercise:
                return self._send(404, {"error": f"ejercicio desconocido: {exercise}"})
            except Exception:
                return self._send(500, {"error": "error interno"})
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
