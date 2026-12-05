from pathlib import Path

import pytest

from tutoria.config import DEFAULT_SALT, ROOT, Settings

_ENV_VARS = [
    "TUTORIA_ENV", "TUTORIA_HOST", "TUTORIA_PORT", "TUTORIA_LOG_LEVEL", "TUTORIA_CORS_ORIGINS",
    "TUTORIA_DB", "TUTORIA_DB_TIMEOUT_MS", "TUTORIA_SALT", "TUTORIA_EXERCISES",
    "TUTORIA_MATERIAL_DIR", "TUTORIA_MAX_CODE_LINES", "TUTORIA_SIMILARITY_THRESHOLD",
    "TUTORIA_MAX_REGENERATIONS", "TUTORIA_TOP_K", "TUTORIA_MIN_RETRIEVAL_SCORE",
    "TUTORIA_HISTORY_TURNS", "TUTORIA_RETRIEVER", "TUTORIA_CHROMA_DIR",
    "TUTORIA_CHROMA_COLLECTION", "TUTORIA_EMBEDDING_MODEL", "TUTORIA_EMBEDDING_DEVICE",
    "TUTORIA_CHUNK_SIZE", "TUTORIA_CHUNK_OVERLAP", "TUTORIA_REQUIRE_ONBOARDING",
    "TUTORIA_TEACHER_TOKEN", "TUTORIA_AUTH_REQUIRED", "TUTORIA_AUTH_SECRET",
    "TUTORIA_TOKEN_TTL_HOURS", "TUTORIA_LOGIN_RATE_LIMIT", "TUTORIA_TRACE_RATE_LIMIT",
    "TUTORIA_TRACE_DETAIL", "TUTORIA_TRACE_RETENTION_DAYS",
]


@pytest.fixture(autouse=True)
def clean_tutoria_env(monkeypatch):
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_are_project_relative_and_absolute():
    settings = Settings()
    assert Path(settings.db_path).is_absolute()
    assert Path(settings.db_path) == ROOT / "data" / "tutoria.db"
    assert settings.exercises_path == ROOT / "data" / "exercises.json"
    assert settings.material_dir == ROOT / "data" / "material"
    assert settings.environment == "development"
    assert settings.pseudonym_salt == DEFAULT_SALT
    assert settings.retriever_backend == "chroma"
    assert settings.chroma_dir == ROOT / "data" / "chroma"
    assert settings.chroma_collection == "tutoria_material"
    assert settings.embedding_model == "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    assert settings.embedding_device == "cpu"
    assert settings.chunk_size == 800
    assert settings.chunk_overlap == 120


def test_relative_db_path_is_resolved_against_project_root():
    settings = Settings(db_path="var/tutoria.db")
    assert Path(settings.db_path) == ROOT / "var" / "tutoria.db"


def test_memory_database_is_preserved():
    assert Settings(db_path=":memory:").db_path == ":memory:"


def test_environment_overrides(monkeypatch, tmp_path):
    db = tmp_path / "custom.db"
    monkeypatch.setenv("TUTORIA_DB", str(db))
    monkeypatch.setenv("TUTORIA_PORT", "9100")
    monkeypatch.setenv("TUTORIA_SALT", "sal-propia")
    monkeypatch.setenv("TUTORIA_CORS_ORIGINS", "http://a.test, http://b.test")
    monkeypatch.setenv("TUTORIA_MAX_CODE_LINES", "7")
    monkeypatch.setenv("TUTORIA_SIMILARITY_THRESHOLD", "0.9")
    monkeypatch.setenv("TUTORIA_EXERCISES", "custom/exercises.json")
    monkeypatch.setenv("TUTORIA_MATERIAL_DIR", "custom/material")
    monkeypatch.setenv("TUTORIA_RETRIEVER", "tfidf")
    monkeypatch.setenv("TUTORIA_CHROMA_DIR", "custom/chroma")
    monkeypatch.setenv("TUTORIA_CHROMA_COLLECTION", "mi_coleccion")
    monkeypatch.setenv("TUTORIA_EMBEDDING_MODEL", "modelo/prueba")
    monkeypatch.setenv("TUTORIA_EMBEDDING_DEVICE", "cpu")
    monkeypatch.setenv("TUTORIA_CHUNK_SIZE", "500")
    monkeypatch.setenv("TUTORIA_CHUNK_OVERLAP", "50")

    settings = Settings()
    assert settings.db_path == str(db)
    assert settings.port == 9100
    assert settings.pseudonym_salt == "sal-propia"
    assert settings.cors_origins == ("http://a.test", "http://b.test")
    assert settings.max_code_lines == 7
    assert settings.similarity_threshold == pytest.approx(0.9)
    assert settings.exercises_path == ROOT / "custom" / "exercises.json"
    assert settings.material_dir == ROOT / "custom" / "material"
    assert settings.retriever_backend == "tfidf"
    assert settings.chroma_dir == ROOT / "custom" / "chroma"
    assert settings.chroma_collection == "mi_coleccion"
    assert settings.embedding_model == "modelo/prueba"
    assert settings.embedding_device == "cpu"
    assert settings.chunk_size == 500
    assert settings.chunk_overlap == 50


def test_invalid_environment_number_has_clear_error(monkeypatch):
    monkeypatch.setenv("TUTORIA_PORT", "no-es-un-puerto")
    with pytest.raises(ValueError, match="TUTORIA_PORT"):
        Settings()


def test_production_rejects_default_salt():
    with pytest.raises(ValueError, match="TUTORIA_SALT"):
        Settings(environment="production").validate()


def test_production_accepts_custom_salt():
    Settings(environment="production", pseudonym_salt="sal-larga-y-secreta",
             teacher_token="clave-del-docente", auth_required=True,
             auth_secret="secreto-de-produccion").validate()


def test_production_requires_teacher_token():
    with pytest.raises(ValueError, match="TUTORIA_TEACHER_TOKEN"):
        Settings(environment="production", pseudonym_salt="sal-larga-y-secreta",
                 auth_required=True, auth_secret="secreto-de-produccion").validate()


def test_production_requires_auth():
    with pytest.raises(ValueError, match="TUTORIA_AUTH_REQUIRED"):
        Settings(environment="production", pseudonym_salt="sal-larga-y-secreta",
                 teacher_token="clave-del-docente").validate()


def test_production_rejects_default_auth_secret():
    with pytest.raises(ValueError, match="TUTORIA_AUTH_SECRET"):
        Settings(environment="production", pseudonym_salt="sal-larga-y-secreta",
                 teacher_token="clave-del-docente", auth_required=True).validate()


def test_auth_defaults_are_compatible():
    settings = Settings()
    assert settings.auth_required is False
    assert settings.token_ttl_hours == 12
    assert settings.login_rate_limit == 10
    assert settings.trace_rate_limit == 30
    assert settings.trace_detail is False
    assert settings.trace_retention_days == 90


def test_require_onboarding_reads_boolean_env(monkeypatch):
    monkeypatch.setenv("TUTORIA_REQUIRE_ONBOARDING", "true")
    assert Settings().require_onboarding is True
    monkeypatch.setenv("TUTORIA_REQUIRE_ONBOARDING", "quizás")
    with pytest.raises(ValueError, match="TUTORIA_REQUIRE_ONBOARDING"):
        Settings()


@pytest.mark.parametrize("kwargs", [
    {"similarity_threshold": 1.5},
    {"max_code_lines": -1},
    {"max_regenerations": -1},
    {"top_k": 0},
    {"min_retrieval_score": -0.1},
    {"history_turns": -1},
    {"port": 0},
    {"db_busy_timeout_ms": -1},
    {"pseudonym_salt": "   "},
    {"retriever_backend": "otro"},
    {"embedding_model": "   "},
    {"chunk_size": 0},
    {"chunk_size": 100, "chunk_overlap": 100},
    {"chunk_size": 100, "chunk_overlap": -1},
    {"chroma_collection": "ab"},
    {"chroma_collection": ".coleccion"},
    {"chroma_collection": "coleccion con espacios"},
])
def test_validate_rejects_out_of_range_values(kwargs):
    with pytest.raises(ValueError):
        Settings(**kwargs).validate()
