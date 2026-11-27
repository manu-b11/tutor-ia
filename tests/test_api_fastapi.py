import pytest
from fastapi.testclient import TestClient

from tutoria.api_fastapi import create_app
from tutoria.config import Settings
from tutoria.factory import build_service
from tutoria.llm import MockLLM
from tutoria.store import Store


@pytest.fixture
def client(settings):
    service = build_service(settings=settings, llm=MockLLM(), store=Store(":memory:"))
    app = create_app(settings=settings, service=service)
    with TestClient(app) as test_client:
        yield test_client


def test_health_checks_database_and_lists_exercises(client):
    assert client.get("/health").json() == {"status": "ok"}
    exercises = client.get("/exercises").json()
    assert len(exercises) == 10
    assert {"id", "title", "statement"} <= set(exercises[0])


def test_chat_roundtrip_and_teacher_summary(client):
    response = client.post("/chat", json={
        "student_id": "ana", "exercise_id": "ej04", "message": "mi código da error",
    })
    assert response.status_code == 200
    body = response.json()
    assert body["level"] == "N0 · Diagnóstico"
    assert body["reply"]
    assert client.get("/teacher/summary").json()["total_interactions"] == 1
    assert client.get("/teacher/summary", params={"exercise_id": "ej04"}).json()["total_interactions"] == 1
    assert client.get("/teacher/summary", params={"exercise_id": "ej01"}).json()["total_interactions"] == 0


def test_unknown_exercise_returns_404(client):
    response = client.post("/chat", json={
        "student_id": "ana", "exercise_id": "ej99", "message": "hola",
    })
    assert response.status_code == 404
    assert "ej99" in response.json()["detail"]


@pytest.mark.parametrize("payload", [
    {},
    {"student_id": "a"},
    {"student_id": "a", "exercise_id": "ej01", "message": ""},
    {"student_id": "a", "exercise_id": "ej01", "message": "x" * 5001},
])
def test_invalid_payload_returns_422(client, payload):
    assert client.post("/chat", json=payload).status_code == 422


def test_cors_allows_configured_origin(client):
    response = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_rejects_unknown_origin(client):
    response = client.get("/health", headers={"Origin": "http://evil.test"})
    assert "access-control-allow-origin" not in response.headers


def test_app_builds_and_closes_its_own_service(tmp_path):
    settings = Settings(db_path=str(tmp_path / "tutoria.db"), retriever_backend="tfidf")
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        assert test_client.get("/health").json() == {"status": "ok"}
        service = test_client.app.state.service
        assert service.store.ping()
    with pytest.raises(Exception):
        service.store.ping()
