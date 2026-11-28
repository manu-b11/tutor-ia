"""API HTTP de TutorIA sobre FastAPI (stack de la propuesta) e interfaz web.

Rutas:
    GET  /                      redirige a la interfaz del estudiante (/app/)
    GET  /docente               redirige al panel docente (/app/docente.html)
    GET  /health, /exercises, /exercises/{id}
    POST /chat                  {"student_id", "exercise_id", "message"}
    GET  /onboarding            módulo de uso ético (RNF5);  POST /onboarding {"student_id", "answers"}
    GET  /onboarding/status?student_id=...
    GET  /progress?student_id=...   progreso, mapa de conceptos y ruta del estudiante
    GET  /teacher/summary, /teacher/dashboard   (encabezado X-Teacher-Token si hay clave)

`server.py` expone las mismas rutas JSON con la biblioteca estándar, sin la interfaz web.

    pip install -r requirements.txt
    uvicorn tutoria.api_fastapi:app --reload

También se puede ejecutar directamente:

    python -m tutoria.api_fastapi
"""
from __future__ import annotations

import secrets
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, ethics
from .config import Settings
from .factory import build_service
from .service import TutorService, UnknownExercise


class ChatRequest(BaseModel):
    student_id: str = Field(min_length=1, max_length=200)
    exercise_id: str = Field(min_length=1, max_length=50)
    message: str = Field(min_length=1, max_length=5000)


class OnboardingRequest(BaseModel):
    student_id: str = Field(min_length=1, max_length=200)
    answers: dict[str, int]


WEB_DIR = Path(__file__).resolve().parent / "web"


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

    def require_teacher(x_teacher_token: str | None = Header(default=None)) -> None:
        """Protege las rutas del docente cuando TUTORIA_TEACHER_TOKEN está definido."""
        expected = settings.teacher_token
        if expected and not secrets.compare_digest(x_teacher_token or "", expected):
            raise HTTPException(status_code=401, detail="clave del docente inválida o ausente")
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

    @app.get("/exercises/{exercise_id}")
    def exercise_detail(exercise_id: str, request: Request) -> dict:
        exercise = request.app.state.service.exercises.get(exercise_id)
        if exercise is None:
            raise UnknownExercise(exercise_id)
        return {"id": exercise.id, "title": exercise.title, "statement": exercise.statement,
                "concepts": exercise.concepts}

    @app.post("/chat")
    def chat(req: ChatRequest, request: Request) -> dict:
        service = request.app.state.service
        if settings.require_onboarding and not service.onboarding_done(req.student_id):
            return JSONResponse(status_code=403, content={
                "detail": "Antes de usar TutorIA completa el módulo de uso responsable.",
                "code": "onboarding_required",
            })
        return asdict(service.handle(req.student_id, req.exercise_id, req.message))

    # --- Módulo de uso ético (RNF5) ---------------------------------------------------

    @app.get("/onboarding")
    def onboarding_content() -> dict:
        return {**ethics.public_content(), "required": settings.require_onboarding}

    @app.get("/onboarding/status")
    def onboarding_status(request: Request, student_id: str = Query(min_length=1, max_length=200)) -> dict:
        return {"completed": request.app.state.service.onboarding_done(student_id),
                "required": settings.require_onboarding}

    @app.post("/onboarding")
    def onboarding_submit(req: OnboardingRequest, request: Request) -> dict:
        return request.app.state.service.complete_onboarding(req.student_id, req.answers)

    # --- Progreso del estudiante y panel docente (RF5) --------------------------------

    @app.get("/progress")
    def progress(request: Request, student_id: str = Query(min_length=1, max_length=200)) -> dict:
        return request.app.state.service.progress(student_id)

    @app.get("/trace")
    def trace(request: Request, student_id: str = Query(min_length=1, max_length=200),
              exercise_id: str | None = None, limit: int = Query(default=20, ge=1, le=100)) -> list[dict]:
        return request.app.state.service.traces(student_id, exercise_id, limit)

    @app.get("/teacher/traces", dependencies=[Depends(require_teacher)])
    def teacher_traces(request: Request, exercise_id: str | None = None,
                       limit: int = Query(default=50, ge=1, le=200)) -> list[dict]:
        return request.app.state.service.teacher_traces(exercise_id, limit)

    @app.get("/teacher/summary", dependencies=[Depends(require_teacher)])
    def teacher_summary(request: Request, exercise_id: str | None = None) -> dict:
        return request.app.state.service.store.summary(exercise_id)

    @app.get("/teacher/dashboard", dependencies=[Depends(require_teacher)])
    def teacher_dashboard(request: Request) -> dict:
        return request.app.state.service.dashboard()

    # --- Interfaz web (estudiante y docente) ------------------------------------------

    if WEB_DIR.is_dir():
        app.mount("/app", StaticFiles(directory=WEB_DIR, html=True), name="web")

        @app.get("/", include_in_schema=False)
        def root() -> RedirectResponse:
            return RedirectResponse(url="/app/")

        @app.get("/docente", include_in_schema=False)
        def teacher_page() -> RedirectResponse:
            return RedirectResponse(url="/app/docente.html")

    return app


app = create_app()


def main() -> None:
    import uvicorn

    settings = Settings()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level=settings.log_level)


if __name__ == "__main__":
    main()
