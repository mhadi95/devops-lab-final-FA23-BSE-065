"""Unit tests for users-service.

The database functions are replaced with fakes (monkeypatch), so these tests
check the service logic only and need no PostgreSQL server.
"""
import psycopg2
import pytest

import app as users_app

SAMPLE = {"id": 1, "name": "Ali Khan", "email": "ali@example.com",
          "created_at": "2026-12-21T10:00:00"}


@pytest.fixture
def client():
    users_app.app.config["TESTING"] = True
    return users_app.app.test_client()


def test_health_reports_service_name(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["service"] == "users-service"


def test_list_users_returns_all_users(client, monkeypatch):
    monkeypatch.setattr(users_app, "db_list_users", lambda: [SAMPLE])
    resp = client.get("/users")
    assert resp.status_code == 200
    assert resp.get_json() == [SAMPLE]


def test_get_existing_user(client, monkeypatch):
    monkeypatch.setattr(users_app, "db_get_user",
                        lambda uid: SAMPLE if uid == 1 else None)
    resp = client.get("/users/1")
    assert resp.status_code == 200
    assert resp.get_json()["name"] == "Ali Khan"


def test_get_missing_user_returns_404(client, monkeypatch):
    monkeypatch.setattr(users_app, "db_get_user", lambda uid: None)
    resp = client.get("/users/99")
    assert resp.status_code == 404
    assert "does not exist" in resp.get_json()["error"]


def test_create_user_success(client, monkeypatch):
    saved = {}

    def fake_create(name, email):
        saved.update(name=name, email=email)
        return {"id": 7, "name": name, "email": email, "created_at": None}

    monkeypatch.setattr(users_app, "db_create_user", fake_create)
    resp = client.post("/users", json={"name": "  Sara  ",
                                       "email": "SARA@Example.com"})
    assert resp.status_code == 201
    assert resp.get_json()["id"] == 7
    # name is trimmed and e-mail is stored in lower case
    assert saved == {"name": "Sara", "email": "sara@example.com"}


@pytest.mark.parametrize("payload", [
    {},
    {"name": "Sara"},
    {"email": "sara@example.com"},
    {"name": "   ", "email": "sara@example.com"},
])
def test_create_user_requires_name_and_email(client, payload):
    resp = client.post("/users", json=payload)
    assert resp.status_code == 400
    assert "required" in resp.get_json()["error"]


def test_create_user_rejects_invalid_email(client):
    resp = client.post("/users", json={"name": "Sara", "email": "not-an-email"})
    assert resp.status_code == 400
    assert "not valid" in resp.get_json()["error"]


def test_create_user_rejects_long_name(client):
    resp = client.post("/users", json={"name": "x" * 81,
                                       "email": "a@b.com"})
    assert resp.status_code == 400


def test_create_user_duplicate_email_returns_409(client, monkeypatch):
    def fake_create(name, email):
        raise users_app.DuplicateEmailError(email)

    monkeypatch.setattr(users_app, "db_create_user", fake_create)
    resp = client.post("/users", json={"name": "Sara",
                                       "email": "sara@example.com"})
    assert resp.status_code == 409


def test_ready_when_database_is_up(client, monkeypatch):
    monkeypatch.setattr(users_app, "db_ping", lambda: True)
    resp = client.get("/ready")
    assert resp.status_code == 200
    assert resp.get_json()["database"] == "connected"


def test_ready_when_database_is_down(client, monkeypatch):
    def broken_ping():
        raise psycopg2.OperationalError("connection refused")

    monkeypatch.setattr(users_app, "db_ping", broken_ping)
    resp = client.get("/ready")
    assert resp.status_code == 503
    assert resp.get_json()["status"] == "error"


def test_metrics_endpoint_is_exposed(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"flask_http_request" in resp.data or b"app_info" in resp.data
