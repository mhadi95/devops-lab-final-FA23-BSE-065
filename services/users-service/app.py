"""users-service: stores the students (note authors) of the Student Notes app.

REST API (JSON):
    GET  /users          list all users
    GET  /users/<id>     one user (404 if it does not exist)
    POST /users          create a user   {"name": "...", "email": "..."}
    GET  /health         liveness check (the process is running)
    GET  /ready          readiness check (the database can be reached)
    GET  /metrics        Prometheus metrics (added by prometheus-flask-exporter)

The service owns the "users" table in the PostgreSQL database server.
"""
import os
import re
import time
from contextlib import contextmanager

import psycopg2
import psycopg2.errors
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

SERVICE_NAME = "users-service"
APP_VERSION = os.environ.get("APP_VERSION", "dev")

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "postgres"),
    "port": int(os.environ.get("DB_PORT", "5432")),
    "dbname": os.environ.get("DB_NAME", "notesdb"),
    "user": os.environ.get("DB_USER", "notes"),
    "password": os.environ.get("DB_PASSWORD", "notes"),
}

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = Flask(__name__)

# Exposes /metrics: request count, response time histogram, etc.
metrics = PrometheusMetrics(app, group_by="url_rule",
                            excluded_paths=["/health", "/ready", "/metrics"])
metrics.info("app_info", "Application information",
             service=SERVICE_NAME, version=APP_VERSION)


class DuplicateEmailError(Exception):
    """Raised when a user with the same e-mail address already exists."""


# ---------------------------------------------------------------- database
@contextmanager
def db_cursor():
    """Open a connection, give a cursor, commit, and always close it."""
    conn = psycopg2.connect(connect_timeout=3, **DB_CONFIG)
    try:
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def init_db(retries=30, delay=2):
    """Create the users table, waiting until the database server is up."""
    for attempt in range(1, retries + 1):
        try:
            with db_cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        name VARCHAR(80) NOT NULL,
                        email VARCHAR(120) NOT NULL UNIQUE,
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


def row_to_user(row):
    return {"id": row[0], "name": row[1], "email": row[2],
            "created_at": row[3].isoformat() if row[3] else None}


def db_list_users():
    with db_cursor() as cur:
        cur.execute("SELECT id, name, email, created_at FROM users ORDER BY id")
        return [row_to_user(r) for r in cur.fetchall()]


def db_get_user(user_id):
    with db_cursor() as cur:
        cur.execute("SELECT id, name, email, created_at FROM users "
                    "WHERE id = %s", (user_id,))
        row = cur.fetchone()
        return row_to_user(row) if row else None


def db_create_user(name, email):
    try:
        with db_cursor() as cur:
            cur.execute("INSERT INTO users (name, email) VALUES (%s, %s) "
                        "RETURNING id, name, email, created_at", (name, email))
            return row_to_user(cur.fetchone())
    except psycopg2.errors.UniqueViolation as error:
        raise DuplicateEmailError(email) from error


def db_ping():
    with db_cursor() as cur:
        cur.execute("SELECT 1")
        return cur.fetchone()[0] == 1


# ------------------------------------------------------------------ routes
@app.route("/users", methods=["GET"])
def list_users():
    return jsonify(db_list_users())


@app.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    user = db_get_user(user_id)
    if user is None:
        return jsonify(error=f"User {user_id} does not exist"), 404
    return jsonify(user)


@app.route("/users", methods=["POST"])
def create_user():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    if not name or not email:
        return jsonify(error="Name and e-mail are required"), 400
    if len(name) > 80:
        return jsonify(error="Name must be at most 80 characters"), 400
    if not EMAIL_PATTERN.match(email):
        return jsonify(error="E-mail address is not valid"), 400
    try:
        user = db_create_user(name, email)
    except DuplicateEmailError:
        return jsonify(error=f"A user with e-mail {email} already exists"), 409
    return jsonify(user), 201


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
    app.run(host="0.0.0.0", port=5001)
this is not python (
