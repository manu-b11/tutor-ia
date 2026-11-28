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


# --- Módulo ético, progreso, panel docente e interfaz web -----------------------------

from tutoria import ethics  # noqa: E402

RIGHT_ANSWERS = {q["id"]: q["answer"] for q in ethics.ONBOARDING["quiz"]}


def _client_with(settings_kwargs: dict):
    settings = Settings(db_path=":memory:", pseudonym_salt="sal-de-prueba", retriever_backend="tfidf",
                        **settings_kwargs)
    service = build_service(settings=settings, llm=MockLLM(), store=Store(":memory:"))
    return TestClient(create_app(settings=settings, service=service))


def test_onboarding_flow_and_required_gate():
    with _client_with({"require_onboarding": True}) as c:
        chat = {"student_id": "ana", "exercise_id": "ej04", "message": "mi código da error"}
        blocked = c.post("/chat", json=chat)
        assert blocked.status_code == 403 and blocked.json()["code"] == "onboarding_required"
        content = c.get("/onboarding").json()
        assert content["required"] is True and len(content["quiz"]) == 3
        assert c.get("/onboarding/status", params={"student_id": "ana"}).json()["completed"] is False
        assert c.post("/onboarding", json={"student_id": "ana", "answers": RIGHT_ANSWERS}).json()["passed"]
        assert c.get("/onboarding/status", params={"student_id": "ana"}).json()["completed"] is True
        assert c.post("/chat", json=chat).status_code == 200


def test_progress_and_dashboard_endpoints(client):
    client.post("/chat", json={"student_id": "ana", "exercise_id": "ej04", "message": "ya lo resolví"})
    progress = client.get("/progress", params={"student_id": "ana"}).json()
    assert progress["totals"]["resolved"] == 1
    dashboard = client.get("/teacher/dashboard").json()
    assert dashboard["totals"]["resolved"] == 1 and len(dashboard["exercises"]) == 10
    assert client.get("/progress").status_code == 422


def test_teacher_routes_require_token_when_configured():
    with _client_with({"teacher_token": "clave"}) as c:
        assert c.get("/teacher/dashboard").status_code == 401
        assert c.get("/teacher/summary", headers={"X-Teacher-Token": "otra"}).status_code == 401
        assert c.get("/teacher/dashboard", headers={"X-Teacher-Token": "clave"}).status_code == 200
        assert c.get("/progress", params={"student_id": "ana"}).status_code == 200   # el estudiante no necesita clave


def test_exercise_detail_includes_concepts(client):
    body = client.get("/exercises/ej04").json()
    assert body["concepts"] == ["funciones", "ciclos", "acumuladores"]
    assert "reference_solutions" not in body
    assert client.get("/exercises/ej99").status_code == 404


def test_web_interface_is_served(client):
    root = client.get("/", follow_redirects=False)
    assert root.status_code in (302, 307) and root.headers["location"] == "/app/"
    page = client.get("/app/")
    assert page.status_code == 200 and "TutorIA" in page.text and "app.js" in page.text
    assert client.get("/app/docente.html").status_code == 200
    assert client.get("/app/app.js").status_code == 200
    assert client.get("/docente", follow_redirects=False).headers["location"] == "/app/docente.html"
