"""Unit tests for the frontend service.

requests.request / requests.get are replaced with a fake router, so the
tests run without users-service and notes-service.
"""
import pytest
import requests

import app as fe

USERS = [{"id": 1, "name": "Ali Khan", "email": "ali@example.com"}]
NOTES = [{"id": 5, "user_id": 1, "title": "Docker", "body": "Images and containers",
          "created_at": "2026-12-21T10:00:00"}]


class FakeResponse:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data


@pytest.fixture
def client():
    fe.app.config["TESTING"] = True
    return fe.app.test_client()


@pytest.fixture
def backend(monkeypatch):
    """A fake back-end. Tests can switch services off with backend['down']."""
    state = {"down": set(), "sent": []}

    def fake_request(method, url, timeout=None, **kwargs):
        state["sent"].append((method, url, kwargs.get("json")))
        if any(url.startswith(base) for base in state["down"]):
            raise requests.ConnectionError("service down")
        if method == "GET" and url == fe.USERS_URL + "/users":
            return FakeResponse(200, USERS)
        if method == "GET" and url == fe.NOTES_URL + "/notes":
            return FakeResponse(200, [dict(n) for n in NOTES])
        if method == "POST" and url == fe.USERS_URL + "/users":
            return FakeResponse(201, {"id": 2, **kwargs["json"]})
        if method == "POST" and url == fe.NOTES_URL + "/notes":
            if kwargs["json"]["user_id"] == "99":
                return FakeResponse(400, {"error": "User 99 does not exist"})
            return FakeResponse(201, {"id": 6, **kwargs["json"]})
        if method == "DELETE":
            return FakeResponse(200, {"deleted": 5})
        if url.endswith("/ready"):
            return FakeResponse(200, {"status": "ok", "database": "connected"})
        return FakeResponse(404, {"error": "not found"})

    def fake_get(url, timeout=None, **kwargs):
        return fake_request("GET", url, timeout=timeout, **kwargs)

    monkeypatch.setattr(fe.requests, "request", fake_request)
    monkeypatch.setattr(fe.requests, "get", fake_get)
    return state


def test_health_shows_version_and_pod(client):
    data = client.get("/health").get_json()
    assert data["status"] == "ok"
    assert data["service"] == "frontend"
    assert "version" in data and "pod" in data


def test_home_page_combines_users_and_notes(client, backend):
    resp = client.get("/")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Student Notes" in html
    assert "Docker" in html                       # note from notes-service
    assert 'class="note-author">Ali Khan' in html  # author name from users-service


def test_home_page_shows_error_when_users_service_down(client, backend):
    backend["down"].add(fe.USERS_URL)
    html = client.get("/").get_data(as_text=True)
    assert "users-service is not available" in html


def test_add_user_sends_data_to_users_service(client, backend):
    resp = client.post("/users/add", data={"name": "Sara", "email": "sara@x.com"},
                       follow_redirects=True)
    assert "User Sara added." in resp.get_data(as_text=True)
    assert ("POST", fe.USERS_URL + "/users",
            {"name": "Sara", "email": "sara@x.com"}) in backend["sent"]


def test_add_note_requires_all_fields(client, backend):
    resp = client.post("/notes/add", data={"user_id": "1", "title": "", "body": "x"},
                       follow_redirects=True)
    assert "Please choose a user" in resp.get_data(as_text=True)
    assert not any(m == "POST" for m, _, _ in backend["sent"])


def test_add_note_success(client, backend):
    resp = client.post("/notes/add",
                       data={"user_id": "1", "title": "K8s", "body": "Pods"},
                       follow_redirects=True)
    assert "Note &#39;K8s&#39; saved." in resp.get_data(as_text=True)


def test_add_note_shows_error_from_notes_service(client, backend):
    resp = client.post("/notes/add",
                       data={"user_id": "99", "title": "t", "body": "b"},
                       follow_redirects=True)
    assert "User 99 does not exist" in resp.get_data(as_text=True)


def test_api_status_all_up(client, backend):
    resp = client.get("/api/status")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["users-service"]["status"] == "UP"
    assert data["notes-service"]["database"] == "connected"


def test_api_status_reports_down_service(client, backend):
    backend["down"].add(fe.NOTES_URL)
    resp = client.get("/api/status")
    assert resp.status_code == 503
    assert resp.get_json()["notes-service"]["status"] == "DOWN"
