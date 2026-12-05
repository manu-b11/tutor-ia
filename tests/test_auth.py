import logging
import threading
import time

import pytest
import requests
from fastapi.testclient import TestClient

from tutoria.access import log_access
from tutoria.api_fastapi import create_app
from tutoria.auth import generate_code, issue_token, verify_token
from tutoria.config import Settings
from tutoria.factory import build_service
from tutoria.llm import MockLLM
from tutoria.server import create_server
from tutoria.store import Store

SECRET = "secreto-de-prueba-para-firmar"


@pytest.fixture(autouse=True)
def _aislado_del_entorno(monkeypatch):
    # Las pruebas no deben depender del .env local del desarrollador.
    monkeypatch.setenv("TUTORIA_METACOGNITION", "0")
    monkeypatch.setenv("TUTORIA_REQUIRE_ONBOARDING", "0")


def make_client(**kwargs):
    defaults = dict(db_path=":memory:", pseudonym_salt="sal-de-prueba", retriever_backend="tfidf",
                    require_onboarding=False, auth_required=True, auth_secret=SECRET)
    defaults.update(kwargs)
    settings = Settings(**defaults)
    service = build_service(settings=settings, llm=MockLLM(), store=Store(":memory:"))
    return TestClient(create_app(settings=settings, service=service)), settings


@pytest.fixture
def auth_client():
    client, settings = make_client()
    with client as test_client:
        yield test_client, settings


def login(client, code):
    return client.post("/auth/login", json={"code": code})


def login_student(client, settings):
    code = generate_code(settings.auth_secret)
    student = code.split(".", 1)[0]
    response = login(client, code)
    assert response.status_code == 200
    return student, response.json()["token"]


def bearer(token):
    return {"Authorization": "Bearer " + token}


# --- Códigos y tokens -----------------------------------------------------------------

def test_codigo_valido_devuelve_token(auth_client):
    client, settings = auth_client
    code = generate_code(settings.auth_secret)
    response = login(client, code)
    assert response.status_code == 200
    body = response.json()
    assert body["student_id"] == code.split(".", 1)[0]
    claims = verify_token(body["token"], settings.auth_secret)
    assert claims and claims["sub"] == body["student_id"]


def test_codigo_alterado_devuelve_401(auth_client):
    client, settings = auth_client
    code = generate_code(settings.auth_secret)
    altered = code[:-1] + ("a" if code[-1] != "a" else "b")
    assert login(client, altered).status_code == 401


def test_token_vencido_devuelve_401(auth_client):
    client, settings = auth_client
    token = issue_token("abc123", settings.auth_secret, -1)
    response = client.get("/trace", params={"student_id": "abc123"}, headers=bearer(token))
    assert response.status_code == 401


# --- Protección de /chat, /progress y /trace ------------------------------------------

def test_trace_sin_token_devuelve_401(auth_client):
    client, _ = auth_client
    assert client.get("/trace", params={"student_id": "ana"}).status_code == 401


def test_trace_con_token_de_otro_estudiante_devuelve_403(auth_client):
    client, settings = auth_client
    _, token = login_student(client, settings)
    response = client.get("/trace", params={"student_id": "otro"}, headers=bearer(token))
    assert response.status_code == 403


def test_trace_propio_devuelve_200_y_resumen(auth_client):
    client, settings = auth_client
    student, token = login_student(client, settings)
    chat = client.post("/chat", json={
        "student_id": student, "exercise_id": "ej04", "message": "mi código da error",
    }, headers=bearer(token))
    assert chat.status_code == 200
    traces = client.get("/trace", params={"student_id": student}, headers=bearer(token)).json()
    assert len(traces) == 1
    assert "query" not in traces[0] and "reply" not in traces[0]
    assert traces[0]["explanation"]


def test_trace_detail_solo_con_la_variable_activa():
    client, settings = make_client(trace_detail=True)
    with client:
        _, token = login_student(client, settings)
        client.post("/chat", json={"exercise_id": "ej04", "message": "mi código da error"},
                    headers=bearer(token))
        trace = client.get("/trace", params={"detail": "true"}, headers=bearer(token)).json()[0]
        assert "query" in trace and "reply" in trace


def test_chat_sin_student_id_usa_el_token(auth_client):
    client, settings = auth_client
    _, token = login_student(client, settings)
    response = client.post("/chat", json={
        "exercise_id": "ej04", "message": "mi código da error",
    }, headers=bearer(token))
    assert response.status_code == 200
    assert len(client.get("/trace", headers=bearer(token)).json()) == 1


def test_chat_con_otro_student_id_devuelve_403(auth_client):
    client, settings = auth_client
    _, token = login_student(client, settings)
    response = client.post("/chat", json={
        "student_id": "otro", "exercise_id": "ej04", "message": "mi código da error",
    }, headers=bearer(token))
    assert response.status_code == 403


def test_progress_usa_la_identidad_del_token(auth_client):
    client, settings = auth_client
    student, token = login_student(client, settings)
    response = client.get("/progress", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["totals"]["exercises"] == 10


def test_auth_desactivada_conserva_el_modo_anterior():
    client, _ = make_client(auth_required=False)
    with client:
        chat = client.post("/chat", json={
            "student_id": "ana", "exercise_id": "ej04", "message": "mi código da error",
        })
        assert chat.status_code == 200
        assert client.get("/trace", params={"student_id": "ana"}).status_code == 200
        assert client.get("/progress", params={"student_id": "ana"}).status_code == 200


# --- Límites de tasa ------------------------------------------------------------------

def test_limite_de_login_devuelve_429():
    client, _ = make_client(login_rate_limit=2)
    with client:
        assert login(client, "invalido").status_code == 401
        assert login(client, "invalido").status_code == 401
        assert login(client, "invalido").status_code == 429


def test_limite_de_trace_devuelve_429():
    client, settings = make_client(trace_rate_limit=2)
    with client:
        _, token = login_student(client, settings)
        assert client.get("/trace", headers=bearer(token)).status_code == 200
        assert client.get("/trace", headers=bearer(token)).status_code == 200
        assert client.get("/trace", headers=bearer(token)).status_code == 429


# --- Retención y registro de accesos --------------------------------------------------

def test_retencion_borra_trazas_e_interacciones_antiguas():
    store = Store(":memory:")
    interaction, ts = store.log_interaction(
        student="est", exercise="e1", intent="otra", level=0, query="q", reply="r",
    )
    store.log_trace(interaction, {"query": "q", "reply": "r"})
    assert store.purge_old_traces(90) == 0
    assert store.purge_old_traces(90, now=ts + 91 * 86_400) == 1
    assert store.traces("est") == []


def test_factory_purga_al_arrancar():
    store = Store(":memory:")
    interaction, _ = store.log_interaction(
        student="est", exercise="e1", intent="otra", level=0, query="q", reply="r",
    )
    store.log_trace(interaction, {"query": "q", "reply": "r"})
    with store._lock, store._conn:
        store._conn.execute("UPDATE interactions SET ts=? WHERE id=?",
                            (time.time() - 100 * 86_400, interaction))
    settings = Settings(db_path=":memory:", retriever_backend="tfidf", trace_retention_days=90)
    build_service(settings=settings, llm=MockLLM(), store=store)
    assert store.traces("est") == []


def test_registro_de_accesos_no_incluye_identificadores(caplog):
    with caplog.at_level(logging.INFO, logger="tutoria.access"):
        log_access("/trace", 200)
    assert "route=/trace" in caplog.text and "status=200" in caplog.text
    assert "student" not in caplog.text and "code" not in caplog.text


def test_servidor_estandar_tambien_protege_trace():
    settings = Settings(db_path=":memory:", pseudonym_salt="sal-de-prueba",
                        retriever_backend="tfidf", require_onboarding=False,
                        auth_required=True, auth_secret=SECRET)
    service = build_service(settings=settings, llm=MockLLM(), store=Store(":memory:"))
    server = create_server(service, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        code = generate_code(SECRET)
        student = code.split(".", 1)[0]
        token = requests.post(base + "/auth/login", json={"code": code}).json()["token"]
        headers = bearer(token)
        assert requests.get(base + "/trace").status_code == 401
        assert requests.get(base + "/trace", params={"student_id": student},
                            headers=headers).status_code == 200
        assert requests.get(base + "/trace", params={"student_id": "otro"},
                            headers=headers).status_code == 403
        assert requests.post(base + "/chat", json={
            "student_id": student, "exercise_id": "ej04", "message": "mi código da error",
        }, headers=headers).status_code == 200
    finally:
        server.shutdown()
        server.server_close()
