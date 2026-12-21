"""frontend: the web interface of the Student Notes app.

The frontend has no database of its own. Every page is built by calling
the two back-end microservices over HTTP (REST/JSON):

    browser --> frontend --> users-service --> PostgreSQL (users table)
                         --> notes-service --> PostgreSQL (notes table)
                                           +-> users-service (check author)

Pages:
    GET  /                     home page: users, notes and the two forms
    POST /users/add            add a user (calls users-service)
    POST /notes/add            add a note (calls notes-service)
    POST /notes/<id>/delete    delete a note (calls notes-service)
    GET  /status               status page of all services and the database
    GET  /api/status           the same as JSON (200 = all up, 503 = a problem)
    GET  /api/users            list of users as JSON (used by the load test)
    GET  /health               liveness check, also shows version and pod name
    GET  /metrics              Prometheus metrics
"""
import os
import socket

import requests
from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   url_for)
from prometheus_flask_exporter import PrometheusMetrics

SERVICE_NAME = "frontend"
APP_VERSION = os.environ.get("APP_VERSION", "dev")
USERS_URL = os.environ.get("USERS_URL", "http://users-service:5001")
NOTES_URL = os.environ.get("NOTES_URL", "http://notes-service:5002")
HTTP_TIMEOUT = float(os.environ.get("HTTP_TIMEOUT", "3"))
POD_NAME = socket.gethostname()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "student-notes-dev-key")
metrics = PrometheusMetrics(app, group_by="url_rule",
                            excluded_paths=["/health", "/metrics"])
metrics.info("app_info", "Application information",
             service=SERVICE_NAME, version=APP_VERSION)


class ServiceError(Exception):
    """A back-end service could not be reached or gave a server error."""


def call(method, url, **kwargs):
    """Send one HTTP request to a back-end service."""
    try:
        resp = requests.request(method, url, timeout=HTTP_TIMEOUT, **kwargs)
    except requests.RequestException as error:
        raise ServiceError(f"{url} is not reachable") from error
    if resp.status_code >= 500:
        raise ServiceError(f"{url} answered HTTP {resp.status_code}")
    return resp


def error_text(resp, default):
    try:
        return resp.json().get("error", default)
    except ValueError:
        return default


@app.context_processor
def page_info():
    """Values shown in the footer of every page."""
    return {"version": APP_VERSION, "pod": POD_NAME}


@app.route("/")
def index():
    errors, users, notes = [], [], []
    try:
        users = call("GET", f"{USERS_URL}/users").json()
    except ServiceError:
        errors.append("users-service is not available")
    try:
        notes = call("GET", f"{NOTES_URL}/notes", params={"limit": 50}).json()
    except ServiceError:
        errors.append("notes-service is not available")

    names = {u["id"]: u["name"] for u in users}
    for note in notes:
        note["author"] = names.get(note["user_id"], f"User #{note['user_id']}")
    return render_template("index.html", users=users, notes=notes,
                           errors=errors)


@app.route("/users/add", methods=["POST"])
def add_user():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    if not name or not email:
        flash("Please enter a name and an e-mail address.", "error")
        return redirect(url_for("index"))
    try:
        resp = call("POST", f"{USERS_URL}/users",
                    json={"name": name, "email": email})
    except ServiceError:
        flash("users-service is not available, user not saved.", "error")
        return redirect(url_for("index"))
    if resp.status_code == 201:
        flash(f"User {name} added.", "success")
    else:
        flash(error_text(resp, "User could not be added."), "error")
    return redirect(url_for("index"))


@app.route("/notes/add", methods=["POST"])
def add_note():
    user_id = request.form.get("user_id", "").strip()
    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    if not user_id or not title or not body:
        flash("Please choose a user and enter a title and note text.", "error")
        return redirect(url_for("index"))
    try:
        resp = call("POST", f"{NOTES_URL}/notes",
                    json={"user_id": user_id, "title": title, "body": body})
    except ServiceError:
        flash("notes-service is not available, note not saved.", "error")
        return redirect(url_for("index"))
    if resp.status_code == 201:
        flash(f"Note '{title}' saved.", "success")
    else:
        flash(error_text(resp, "Note could not be saved."), "error")
    return redirect(url_for("index"))


@app.route("/notes/<int:note_id>/delete", methods=["POST"])
def delete_note(note_id):
    try:
        resp = call("DELETE", f"{NOTES_URL}/notes/{note_id}")
        if resp.status_code == 200:
            flash("Note deleted.", "success")
        else:
            flash(error_text(resp, "Note could not be deleted."), "error")
    except ServiceError:
        flash("notes-service is not available, note not deleted.", "error")
    return redirect(url_for("index"))


def check_services():
    """Ask every back-end service whether it (and its database) is ready."""
    result = {"frontend": {"status": "UP", "version": APP_VERSION,
                           "pod": POD_NAME}}
    for name, base in (("users-service", USERS_URL),
                       ("notes-service", NOTES_URL)):
        try:
            resp = requests.get(f"{base}/ready", timeout=HTTP_TIMEOUT)
            data = resp.json()
            result[name] = {
                "status": "UP" if resp.status_code == 200 else "DOWN",
                "database": data.get("database", "unknown"),
            }
        except (requests.RequestException, ValueError):
            result[name] = {"status": "DOWN", "database": "unknown"}
    all_up = all(s["status"] == "UP" for s in result.values())
    return result, all_up


@app.route("/status")
def status_page():
    services, all_up = check_services()
    return render_template("status.html", services=services, all_up=all_up)


@app.route("/api/status")
def api_status():
    services, all_up = check_services()
    return jsonify(services), (200 if all_up else 503)


@app.route("/api/users")
def api_users():
    try:
        return jsonify(call("GET", f"{USERS_URL}/users").json())
    except ServiceError as error:
        return jsonify(error=str(error)), 503


@app.route("/health")
def health():
    return jsonify(status="ok", service=SERVICE_NAME, version=APP_VERSION,
                   pod=POD_NAME)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
