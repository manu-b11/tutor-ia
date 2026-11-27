"""API HTTP de TutorIA sobre FastAPI (stack de la propuesta).

Expone las mismas rutas que `server.py`, pero con el ciclo de vida de FastAPI,
CORS configurable y cierre ordenado de SQLite.

    pip install -r requirements.txt
    uvicorn tutoria.api_fastapi:app --reload

También se puede ejecutar directamente:

    python -m tutoria.api_fastapi
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .config import Settings
from .factory import build_service
from .service import TutorService, UnknownExercise


class ChatRequest(BaseModel):
    student_id: str = Field(min_length=1, max_length=200)
    exercise_id: str = Field(min_length=1, max_length=50)
    message: str = Field(min_length=1, max_length=5000)


def create_app(settings: Settings | None = None,
               service: TutorService | None = None) -> FastAPI:
    """Crea la aplicación FastAPI.

    Si no se inyecta un servicio, se construye al arrancar (lifespan) y se cierra
    su conexión SQLite al apagar. Así el import del módulo no abre la base de datos.
    """
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owns_service = service is None
        app.state.service = service or build_service(settings)
        app.state.owns_service = owns_service
        try:
            yield
        finally:
            if owns_service:
                app.state.service.close()

    app = FastAPI(title="TutorIA", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.exception_handler(UnknownExercise)
    async def unknown_exercise_handler(request: Request, exc: UnknownExercise) -> JSONResponse:
        exercise_id = exc.args[0] if exc.args else ""
        return JSONResponse(status_code=404, content={"detail": f"ejercicio desconocido: {exercise_id}"})

    @app.get("/health")
    def health(request: Request) -> dict:
        # Falla con 500 si SQLite no responde; no se limita a decir "ok" a ciegas.
        request.app.state.service.store.ping()
        return {"status": "ok"}

    @app.get("/exercises")
    def exercises(request: Request) -> list[dict]:
        return [
            {"id": e.id, "title": e.title, "statement": e.statement}
            for e in request.app.state.service.exercises.values()
        ]

    @app.post("/chat")
    def chat(req: ChatRequest, request: Request) -> dict:
        return asdict(
            request.app.state.service.handle(req.student_id, req.exercise_id, req.message)
        )

    @app.get("/teacher/summary")
    def teacher_summary(request: Request, exercise_id: str | None = None) -> dict:
        return request.app.state.service.store.summary(exercise_id)

    return app


app = create_app()


def main() -> None:
    import uvicorn

    settings = Settings()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level=settings.log_level)


if __name__ == "__main__":
    main()
