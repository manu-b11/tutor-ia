"""Configuración centralizada de TutorIA.

Los valores se leen de variables de entorno (y de un archivo `.env` en la raíz del
proyecto, si existe). Los umbrales pedagógicos vienen de la propuesta (sección 7)
y se pueden calibrar sin tocar el código.

Variables principales:
    TUTORIA_ENV                 development | production
    TUTORIA_HOST / TUTORIA_PORT host y puerto de FastAPI
    TUTORIA_LOG_LEVEL           nivel de log de Uvicorn
    TUTORIA_CORS_ORIGINS        orígenes permitidos, separados por comas
    TUTORIA_DB                  ruta de SQLite (o ":memory:")
    TUTORIA_SALT                sal para seudonimizar estudiantes (RNF2)
    TUTORIA_EXERCISES           ruta del banco de ejercicios
    TUTORIA_MATERIAL_DIR        directorio del material del curso
    TUTORIA_REQUIRE_ONBOARDING  exige el módulo de uso ético antes del chat (RNF5)
    TUTORIA_TEACHER_TOKEN       clave del panel docente (obligatoria en producción)

Autenticación de estudiantes:
    TUTORIA_AUTH_REQUIRED       exige token de estudiante (obligatorio en producción)
    TUTORIA_AUTH_SECRET         secreto para firmar códigos y tokens (obligatorio en producción)
    TUTORIA_TOKEN_TTL_HOURS     vigencia del token de estudiante (12 por defecto)
    TUTORIA_LOGIN_RATE_LIMIT    intentos de login por IP y minuto (10 por defecto)
    TUTORIA_TRACE_RATE_LIMIT    solicitudes a /trace por IP y minuto (30 por defecto)
    TUTORIA_TRACE_DETAIL        permite detail=true en trazas (apagado por defecto)
    TUTORIA_TRACE_RETENTION_DAYS  días que se conservan las trazas (90 por defecto)

RAG (ChromaDB):
    TUTORIA_RETRIEVER           chroma (principal) | tfidf (compatibilidad temporal)
    TUTORIA_CHROMA_DIR          directorio persistente de ChromaDB
    TUTORIA_CHROMA_COLLECTION   nombre de la colección
    TUTORIA_EMBEDDING_MODEL     modelo multilingüe de sentence-transformers
    TUTORIA_EMBEDDING_DEVICE    cpu | cuda | mps
    TUTORIA_CHUNK_SIZE          tamaño máximo de fragmento en caracteres
    TUTORIA_CHUNK_OVERLAP       solapamiento entre fragmentos
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SALT = "cambiar-esta-sal"
DEFAULT_AUTH_SECRET = "cambiar-esta-clave-de-autenticacion"

# No sobreescribe variables ya definidas en el entorno del proceso.
load_dotenv(ROOT / ".env", override=False)


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return value.strip() if value is not None and value.strip() else default


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} debe ser un entero, se recibió {value!r}") from exc


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} debe ser un número, se recibió {value!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    lowered = value.strip().lower()
    if lowered in {"1", "true", "si", "sí", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} debe ser true o false, se recibió {value!r}")


def _env_path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _default_db_path() -> str:
    return _env_str("TUTORIA_DB", str(ROOT / "data" / "tutoria.db"))


def _default_cors_origins() -> tuple[str, ...]:
    return _env_list(
        "TUTORIA_CORS_ORIGINS",
        (
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ),
    )


@dataclass(frozen=True)
class Settings:
    # Entorno y servidor
    environment: str = field(default_factory=lambda: _env_str("TUTORIA_ENV", "development").lower())
    host: str = field(default_factory=lambda: _env_str("TUTORIA_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _env_int("TUTORIA_PORT", 8000))
    log_level: str = field(default_factory=lambda: _env_str("TUTORIA_LOG_LEVEL", "info").lower())
    cors_origins: tuple[str, ...] = field(default_factory=_default_cors_origins)

    # Filtro de salida (sección 7.2)
    max_code_lines: int = field(default_factory=lambda: _env_int("TUTORIA_MAX_CODE_LINES", 5))
    similarity_threshold: float = field(
        default_factory=lambda: _env_float("TUTORIA_SIMILARITY_THRESHOLD", 0.85)
    )
    max_regenerations: int = field(default_factory=lambda: _env_int("TUTORIA_MAX_REGENERATIONS", 2))

    # Recuperación (RAG)
    top_k: int = field(default_factory=lambda: _env_int("TUTORIA_TOP_K", 3))
    min_retrieval_score: float = field(
        default_factory=lambda: _env_float("TUTORIA_MIN_RETRIEVAL_SCORE", 0.05)
    )

    # ChromaDB + embeddings multilingües. El paper exige ChromaDB; el modelo
    # concreto no está fijado en el documento, así que se deja configurable.
    retriever_backend: str = field(default_factory=lambda: _env_str("TUTORIA_RETRIEVER", "chroma").lower())
    chroma_dir: Path = field(
        default_factory=lambda: _env_path("TUTORIA_CHROMA_DIR", ROOT / "data" / "chroma")
    )
    chroma_collection: str = field(
        default_factory=lambda: _env_str("TUTORIA_CHROMA_COLLECTION", "tutoria_material")
    )
    embedding_model: str = field(
        default_factory=lambda: _env_str(
            "TUTORIA_EMBEDDING_MODEL",
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        )
    )
    embedding_device: str = field(
        default_factory=lambda: _env_str("TUTORIA_EMBEDDING_DEVICE", "cpu")
    )
    chunk_size: int = field(default_factory=lambda: _env_int("TUTORIA_CHUNK_SIZE", 800))
    chunk_overlap: int = field(default_factory=lambda: _env_int("TUTORIA_CHUNK_OVERLAP", 120))

    # Historial enviado al modelo (turnos previos del mismo estudiante y ejercicio)
    history_turns: int = field(default_factory=lambda: _env_int("TUTORIA_HISTORY_TURNS", 3))

    # Datos
    db_path: str = field(default_factory=_default_db_path)
    db_busy_timeout_ms: int = field(default_factory=lambda: _env_int("TUTORIA_DB_TIMEOUT_MS", 5000))
    exercises_path: Path = field(
        default_factory=lambda: _env_path("TUTORIA_EXERCISES", ROOT / "data" / "exercises.json")
    )
    material_dir: Path = field(
        default_factory=lambda: _env_path("TUTORIA_MATERIAL_DIR", ROOT / "data" / "material")
    )

    # Módulo de uso ético (RNF5) y acceso al panel docente (RF5)
    require_onboarding: bool = field(default_factory=lambda: _env_bool("TUTORIA_REQUIRE_ONBOARDING", False))
    teacher_token: str = field(default_factory=lambda: _env_str("TUTORIA_TEACHER_TOKEN", ""))

    # Privacidad (RNF2): sal para seudonimizar identificadores. Cámbiala en despliegue.
    pseudonym_salt: str = field(default_factory=lambda: _env_str("TUTORIA_SALT", DEFAULT_SALT))

    # Autenticación de estudiantes y protección de trazas.
    auth_required: bool = field(default_factory=lambda: _env_bool("TUTORIA_AUTH_REQUIRED", False))
    auth_secret: str = field(default_factory=lambda: _env_str("TUTORIA_AUTH_SECRET", DEFAULT_AUTH_SECRET))
    token_ttl_hours: int = field(default_factory=lambda: _env_int("TUTORIA_TOKEN_TTL_HOURS", 12))
    login_rate_limit: int = field(default_factory=lambda: _env_int("TUTORIA_LOGIN_RATE_LIMIT", 10))
    trace_rate_limit: int = field(default_factory=lambda: _env_int("TUTORIA_TRACE_RATE_LIMIT", 30))
    trace_detail: bool = field(default_factory=lambda: _env_bool("TUTORIA_TRACE_DETAIL", False))
    trace_retention_days: int = field(
        default_factory=lambda: _env_int("TUTORIA_TRACE_RETENTION_DAYS", 90)
    )

    def __post_init__(self) -> None:
        # Normaliza rutas: las relativas se resuelven contra la raíz del proyecto,
        # no contra el directorio desde el que se lanzó el proceso.
        if self.db_path != ":memory:":
            db_path = Path(self.db_path).expanduser()
            if not db_path.is_absolute():
                db_path = ROOT / db_path
            object.__setattr__(self, "db_path", str(db_path))

        object.__setattr__(self, "exercises_path", Path(self.exercises_path).expanduser())
        object.__setattr__(self, "material_dir", Path(self.material_dir).expanduser())

        chroma_dir = Path(self.chroma_dir).expanduser()
        if not chroma_dir.is_absolute():
            chroma_dir = ROOT / chroma_dir
        object.__setattr__(self, "chroma_dir", chroma_dir)
        object.__setattr__(self, "cors_origins", tuple(self.cors_origins))

    @property
    def is_production(self) -> bool:
        return self.environment in {"prod", "production"}

    def validate(self) -> None:
        """Valida rangos y evita credenciales por defecto en producción."""
        if not (0 <= self.similarity_threshold <= 1):
            raise ValueError("similarity_threshold debe estar entre 0 y 1")
        if self.max_code_lines < 0:
            raise ValueError("max_code_lines no puede ser negativo")
        if self.max_regenerations < 0:
            raise ValueError("max_regenerations no puede ser negativo")
        if self.top_k < 1:
            raise ValueError("top_k debe ser al menos 1")
        if not (0 <= self.min_retrieval_score <= 1):
            raise ValueError("min_retrieval_score debe estar entre 0 y 1")
        if self.retriever_backend not in {"chroma", "tfidf"}:
            raise ValueError("TUTORIA_RETRIEVER debe ser 'chroma' o 'tfidf'")
        if not self.embedding_model.strip():
            raise ValueError("TUTORIA_EMBEDDING_MODEL no puede estar vacío")
        if self.chunk_size < 1:
            raise ValueError("chunk_size debe ser al menos 1")
        if not (0 <= self.chunk_overlap < self.chunk_size):
            raise ValueError("chunk_overlap debe estar entre 0 y chunk_size - 1")
        if (
            not (3 <= len(self.chroma_collection) <= 512)
            or not all(c.isalnum() or c in "._-" for c in self.chroma_collection)
            or not self.chroma_collection[0].isalnum()
            or not self.chroma_collection[-1].isalnum()
        ):
            raise ValueError(
                "TUTORIA_CHROMA_COLLECTION debe tener entre 3 y 512 caracteres "
                "y solo puede usar letras, números, punto, guion y guion bajo"
            )
        if self.history_turns < 0:
            raise ValueError("history_turns no puede ser negativo")
        if not (1 <= self.port <= 65535):
            raise ValueError("port debe estar entre 1 y 65535")
        if self.db_busy_timeout_ms < 0:
            raise ValueError("db_busy_timeout_ms no puede ser negativo")
        if not self.pseudonym_salt.strip():
            raise ValueError("TUTORIA_SALT no puede estar vacía")
        if self.is_production and self.pseudonym_salt == DEFAULT_SALT:
            raise ValueError(
                "En producción debes definir TUTORIA_SALT con un valor propio y secreto; "
                "la sal por defecto permite reidentificar estudiantes."
            )
        if self.is_production and not self.teacher_token:
            raise ValueError(
                "En producción debes definir TUTORIA_TEACHER_TOKEN para proteger el panel docente."
            )
        if not self.auth_secret.strip():
            raise ValueError("TUTORIA_AUTH_SECRET no puede estar vacío")
        if self.token_ttl_hours < 1:
            raise ValueError("token_ttl_hours debe ser al menos 1")
        if self.login_rate_limit < 1:
            raise ValueError("login_rate_limit debe ser al menos 1")
        if self.trace_rate_limit < 1:
            raise ValueError("trace_rate_limit debe ser al menos 1")
        if self.trace_retention_days < 1:
            raise ValueError("trace_retention_days debe ser al menos 1")
        if self.is_production and not self.auth_required:
            raise ValueError(
                "En producción debes definir TUTORIA_AUTH_REQUIRED=1 para proteger los datos del estudiante."
            )
        if self.is_production and self.auth_secret == DEFAULT_AUTH_SECRET:
            raise ValueError(
                "En producción debes definir TUTORIA_AUTH_SECRET con un valor propio y secreto."
            )
