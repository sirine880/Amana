"""Entry point: `flask run` locally, `gunicorn wsgi:app` when hosted."""

from backend import create_app

app = create_app()
