"""Entry point used by gunicorn: create the table once, then serve the app."""
from app import app, init_db

init_db()
