"""Unit tests for notes-service.

The database functions and the call to users-service are replaced with
fakes, so no PostgreSQL server and no users-service are needed.
"""
import psycopg2
import pytest
import requests

import app as notes_app

NOTE = {"id": 3, "user_id": 1, "title": "DevOps", "body": "Learn Kubernetes",
        "created_at": "2026-12-21T10:00:00"}


@pytest.fixture
def client():
    notes_app.app.config["TESTING"] = True
    return notes_app.app.test_client()


def test_health_reports_service_name(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["service"] == "notes-service"


def test_list_notes_passes_filters(client, monkeypatch):
    calls = {}

    def fake_list(user_id=None, limit=50):
        calls.update(user_id=user_id, limit=limit)
        return [NOTE]

    monkeypatch.setattr(notes_app, "db_list_notes", fake_list)
    resp = client.get("/notes?user_id=1&limit=10")
    assert resp.status_code == 200
    assert resp.get_json() == [NOTE]
    assert calls == {"user_id": 1, "limit": 10}


def test_list_notes_limit_is_capped(client, monkeypatch):
    calls = {}
    monkeypatch.setattr(notes_app, "db_list_notes",
                        lambda user_id=None, limit=50: calls.update(limit=limit) or [])
    client.get("/notes?limit=100000")
    assert calls["limit"] == 200


def test_get_missing_note_returns_404(client, monkeypatch):
    monkeypatch.setattr(notes_app, "db_get_note", lambda nid: None)
    assert client.get("/notes/42").status_code == 404


def test_create_note_success_checks_user_first(client, monkeypatch):
    checked = []
    monkeypatch.setattr(notes_app, "user_exists",
                        lambda uid: checked.append(uid) or True)
    monkeypatch.setattr(notes_app, "db_create_note",
                        lambda uid, t, b: dict(NOTE, user_id=uid, title=t, body=b))
    resp = client.post("/notes", json={"user_id": 1, "title": " DevOps ",
                                       "body": "Learn Kubernetes"})
    assert resp.status_code == 201
    assert resp.get_json()["title"] == "DevOps"
    assert checked == [1]          # users-service was asked about user 1


def test_create_note_for_unknown_user_returns_400(client, monkeypatch):
    monkeypatch.setattr(notes_app, "user_exists", lambda uid: False)
    resp = client.post("/notes", json={"user_id": 99, "title": "t", "body": "b"})
    assert resp.status_code == 400
    assert "does not exist" in resp.get_json()["error"]


def test_create_note_when_users_service_down_returns_503(client, monkeypatch):
    def unreachable(uid):
        raise requests.ConnectionError("users-service down")

    monkeypatch.setattr(notes_app, "user_exists", unreachable)
    resp = client.post("/notes", json={"user_id": 1, "title": "t", "body": "b"})
    assert resp.status_code == 503


@pytest.mark.parametrize("payload, message", [
    ({"title": "t", "body": "b"}, "user_id"),
    ({"user_id": "abc", "title": "t", "body": "b"}, "user_id"),
    ({"user_id": 1, "title": "", "body": "b"}, "required"),
    ({"user_id": 1, "title": "t", "body": "  "}, "required"),
    ({"user_id": 1, "title": "x" * 101, "body": "b"}, "100 characters"),
])
def test_create_note_validation(client, payload, message):
    resp = client.post("/notes", json=payload)
    assert resp.status_code == 400
    assert message in resp.get_json()["error"]


def test_delete_note(client, monkeypatch):
    monkeypatch.setattr(notes_app, "db_delete_note", lambda nid: nid == 3)
    assert client.delete("/notes/3").status_code == 200
    assert client.delete("/notes/4").status_code == 404


def test_user_exists_calls_users_service(monkeypatch):
    class FakeResponse:
        def __init__(self, code):
            self.status_code = code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(str(self.status_code))

    urls = []

    def fake_get(url, timeout):
        urls.append(url)
        return FakeResponse(200 if url.endswith("/1") else 404)

    monkeypatch.setattr(notes_app.requests, "get", fake_get)
    assert notes_app.user_exists(1) is True
    assert notes_app.user_exists(2) is False
    assert urls[0] == notes_app.USERS_URL + "/users/1"


def test_ready_when_database_is_down(client, monkeypatch):
    def broken_ping():
        raise psycopg2.OperationalError("connection refused")

    monkeypatch.setattr(notes_app, "db_ping", broken_ping)
    assert client.get("/ready").status_code == 503
