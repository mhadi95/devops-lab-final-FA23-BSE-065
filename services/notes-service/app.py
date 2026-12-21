"""notes-service: stores the notes of the Student Notes app.

REST API (JSON):
    GET    /notes              list notes (optional ?user_id=..&limit=..)
    GET    /notes/<id>         one note
    POST   /notes              create a note {"user_id": 1, "title": "...", "body": "..."}
    DELETE /notes/<id>         delete a note
    GET    /health             liveness check
    GET    /ready              readiness check (database reachable)
    GET    /metrics            Prometheus metrics

Before a note is saved, this service calls users-service
(GET /users/<id>) to make sure the author exists. This is the
service-to-service dependency of the application.
The service owns the "notes" table in the PostgreSQL database server.
"""
import os
import time
from contextlib import contextmanager

import psycopg2
import requests
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

SERVICE_NAME = "notes-service"
APP_VERSION = os.environ.get("APP_VERSION", "dev")
USERS_URL = os.environ.get("USERS_URL", "http://users-service:5001")
HTTP_TIMEOUT = float(os.environ.get("HTTP_TIMEOUT", "3"))

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "postgres"),
    "port": int(os.environ.get("DB_PORT", "5432")),
    "dbname": os.environ.get("DB_NAME", "notesdb"),
    "user": os.environ.get("DB_USER", "notes"),
    "password": os.environ.get("DB_PASSWORD", "notes"),
}

app = Flask(__name__)
metrics = PrometheusMetrics(app, group_by="url_rule",
                            excluded_paths=["/health", "/ready", "/metrics"])
metrics.info("app_info", "Application information",
             service=SERVICE_NAME, version=APP_VERSION)


# ---------------------------------------------------------------- database
@contextmanager
def db_cursor():
    conn = psycopg2.connect(connect_timeout=3, **DB_CONFIG)
    try:
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def init_db(retries=30, delay=2):
    """Create the notes table, waiting until the database server is up."""
    for attempt in range(1, retries + 1):
        try:
            with db_cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS notes (
                        id SERIAL PRIMARY KEY,
                        user_id INTEGER NOT NULL,
                        title VARCHAR(100) NOT NULL,
                        body TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            print(f"Database ready (attempt {attempt})", flush=True)
            return
        except psycopg2.Error as error:
            print(f"Waiting for database ({attempt}/{retries}): {error}",
                  flush=True)
            time.sleep(delay)
    raise RuntimeError("Database server is not reachable")


def row_to_note(row):
    return {"id": row[0], "user_id": row[1], "title": row[2], "body": row[3],
            "created_at": row[4].isoformat() if row[4] else None}


def db_list_notes(user_id=None, limit=50):
    with db_cursor() as cur:
        if user_id is None:
            cur.execute("SELECT id, user_id, title, body, created_at FROM notes "
                        "ORDER BY id DESC LIMIT %s", (limit,))
        else:
            cur.execute("SELECT id, user_id, title, body, created_at FROM notes "
                        "WHERE user_id = %s ORDER BY id DESC LIMIT %s",
                        (user_id, limit))
        return [row_to_note(r) for r in cur.fetchall()]


def db_get_note(note_id):
    with db_cursor() as cur:
        cur.execute("SELECT id, user_id, title, body, created_at FROM notes "
                    "WHERE id = %s", (note_id,))
        row = cur.fetchone()
        return row_to_note(row) if row else None


def db_create_note(user_id, title, body):
    with db_cursor() as cur:
        cur.execute("INSERT INTO notes (user_id, title, body) VALUES (%s, %s, %s) "
                    "RETURNING id, user_id, title, body, created_at",
                    (user_id, title, body))
        return row_to_note(cur.fetchone())


def db_delete_note(note_id):
    with db_cursor() as cur:
        cur.execute("DELETE FROM notes WHERE id = %s", (note_id,))
        return cur.rowcount > 0


def db_ping():
    with db_cursor() as cur:
        cur.execute("SELECT 1")
        return cur.fetchone()[0] == 1


# ------------------------------------------------- call to users-service
def user_exists(user_id):
    """Ask users-service whether the user exists.

    Raises requests.RequestException when users-service cannot be reached.
    """
    resp = requests.get(f"{USERS_URL}/users/{user_id}", timeout=HTTP_TIMEOUT)
    if resp.status_code == 404:
        return False
    resp.raise_for_status()
    return True


# ------------------------------------------------------------------ routes
@app.route("/notes", methods=["GET"])
def list_notes():
    user_id = request.args.get("user_id", type=int)
    limit = request.args.get("limit", default=50, type=int)
    limit = max(1, min(limit, 200))
    return jsonify(db_list_notes(user_id=user_id, limit=limit))


@app.route("/notes/<int:note_id>", methods=["GET"])
def get_note(note_id):
    note = db_get_note(note_id)
    if note is None:
        return jsonify(error=f"Note {note_id} does not exist"), 404
    return jsonify(note)


@app.route("/notes", methods=["POST"])
def create_note():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    body = str(data.get("body", "")).strip()
    try:
        user_id = int(data.get("user_id"))
    except (TypeError, ValueError):
        return jsonify(error="A valid user_id is required"), 400
    if not title or not body:
        return jsonify(error="Title and note text are required"), 400
    if len(title) > 100:
        return jsonify(error="Title must be at most 100 characters"), 400

    try:
        if not user_exists(user_id):
            return jsonify(error=f"User {user_id} does not exist"), 400
    except requests.RequestException:
        return jsonify(error="users-service is not reachable"), 503

    note = db_create_note(user_id, title, body)
    return jsonify(note), 201


@app.route("/notes/<int:note_id>", methods=["DELETE"])
def delete_note(note_id):
    if not db_delete_note(note_id):
        return jsonify(error=f"Note {note_id} does not exist"), 404
    return jsonify(deleted=note_id)


@app.route("/health")
def health():
    return jsonify(status="ok", service=SERVICE_NAME, version=APP_VERSION)


@app.route("/ready")
def ready():
    try:
        db_ping()
        return jsonify(status="ok", service=SERVICE_NAME,
                       database="connected")
    except psycopg2.Error as error:
        return jsonify(status="error", service=SERVICE_NAME,
                       database=str(error).strip()), 503


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5002)
