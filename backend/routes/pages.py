"""The web pages. They are static files that call the API with fetch()."""

from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from ..extensions import db

pages = Blueprint("pages", __name__)


@pages.get("/")
def home():
    return current_app.send_static_file("index.html")


@pages.get("/c/<string:code>")
def campaign(code):
    return current_app.send_static_file("campaign.html")


@pages.get("/account")
def account():
    return current_app.send_static_file("account.html")


@pages.get("/workspace")
def workspace():
    return current_app.send_static_file("workspace.html")


@pages.get("/developers")
def developers():
    return current_app.send_static_file("developers.html")


@pages.get("/health")
def health():
    db.session.execute(text("SELECT 1"))
    return jsonify(status="ok", demo=current_app.config["DEMO_MODE"])
