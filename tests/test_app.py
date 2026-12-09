import pytest

from app.main import create_app


@pytest.fixture()
def client():
    return create_app().test_client()


def test_health_returns_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_create_and_get_note(client):
    created = client.post("/notes", json={"text": "hello"})
    assert created.status_code == 201
    note_id = created.get_json()["id"]

    fetched = client.get(f"/notes/{note_id}")
    assert fetched.status_code == 200
    assert fetched.get_json()["text"] == "hello"


def test_empty_note_is_rejected(client):
    resp = client.post("/notes", json={"text": "   "})
    assert resp.status_code == 400


def test_missing_note_returns_404(client):
    assert client.get("/notes/999").status_code == 404


def test_delete_note(client):
    note_id = client.post("/notes", json={"text": "bye"}).get_json()["id"]
    assert client.delete(f"/notes/{note_id}").status_code == 204
    assert client.get(f"/notes/{note_id}").status_code == 404


def test_error_endpoint_returns_500(client):
    assert client.get("/error").status_code == 500


def test_metrics_endpoint_exposes_prometheus_data(client):
    client.get("/health")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"http_requests_total" in resp.data
    assert b"http_request_duration_seconds" in resp.data
