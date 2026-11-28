import json
import threading

import pytest
import requests

from tutoria.server import create_server


@pytest.fixture
def base_url(make_service):
    service, _ = make_service()
    server = create_server(service, "127.0.0.1", 0)       # puerto 0 = libre
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_health_and_exercises(base_url):
    assert requests.get(f"{base_url}/health").json() == {"status": "ok"}
    ex = requests.get(f"{base_url}/exercises").json()
    assert len(ex) == 10 and {"id", "title", "statement"} <= set(ex[0])


def test_chat_roundtrip(base_url):
    r = requests.post(f"{base_url}/chat", json={"student_id": "ana", "exercise_id": "ej04", "message": "mi código da error"})
    body = r.json()
    assert r.status_code == 200 and body["level"] == "N0 · Diagnóstico" and body["reply"]
    assert requests.get(f"{base_url}/teacher/summary").json()["total_interactions"] == 1


@pytest.mark.parametrize("payload", [{}, {"student_id": "a"}, {"student_id": "a", "exercise_id": "ej01", "message": ""},
                                      {"student_id": 1, "exercise_id": "ej01", "message": "x"}])
def test_bad_requests_are_400(base_url, payload):
    assert requests.post(f"{base_url}/chat", json=payload).status_code == 400


def test_invalid_json_and_oversize_are_400(base_url):
    assert requests.post(f"{base_url}/chat", data=b"{no es json", headers={"Content-Type": "application/json"}).status_code == 400
    big = json.dumps({"student_id": "a", "exercise_id": "ej01", "message": "x" * 30_000})
    assert requests.post(f"{base_url}/chat", data=big).status_code == 400


def test_unknown_exercise_404_and_unknown_route_404(base_url):
    r = requests.post(f"{base_url}/chat", json={"student_id": "a", "exercise_id": "ej99", "message": "hola"})
    assert r.status_code == 404
    assert requests.get(f"{base_url}/nada").status_code == 404


def test_onboarding_progress_and_dashboard_routes(base_url):
    from tutoria import ethics
    answers = {q["id"]: q["answer"] for q in ethics.ONBOARDING["quiz"]}
    assert "quiz" in requests.get(f"{base_url}/onboarding").json()
    assert requests.post(f"{base_url}/onboarding", json={"student_id": "ana", "answers": answers}).json()["passed"]
    assert requests.get(f"{base_url}/onboarding/status", params={"student_id": "ana"}).json()["completed"]
    assert requests.get(f"{base_url}/progress", params={"student_id": "ana"}).json()["totals"]["exercises"] == 10
    assert requests.get(f"{base_url}/progress").status_code == 400
    assert requests.get(f"{base_url}/teacher/dashboard").json()["totals"]["onboarding_completed"] == 1
    assert requests.post(f"{base_url}/onboarding", json={"student_id": "ana"}).status_code == 400
