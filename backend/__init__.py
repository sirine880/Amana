import secrets

from flask import Flask, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .extensions import api, db, jwt


def create_app(overrides=None):
    app = Flask(__name__, static_folder="../frontend", static_url_path="/static")
    app.config.from_object(Config)
    app.config.update(overrides or {})
    if not app.config["JWT_SECRET_KEY"]:
        if app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql"):
            raise RuntimeError("Set JWT_SECRET_KEY before running on PostgreSQL.")
        # Local development only: tokens stop working when the server restarts.
        app.config["JWT_SECRET_KEY"] = secrets.token_hex(32)

    # Hosting platforms put one proxy in front of the app.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    db.init_app(app)
    jwt.init_app(app)
    api.init_app(app)

    from . import cli, models  # noqa: F401
    from .routes import beneficiaries, campaigns, checks, money, pages, receipts, users

    for module in (users, beneficiaries, campaigns, money, receipts, checks):
        api.register_blueprint(module.blp, url_prefix="/api/v1")
    app.register_blueprint(pages.pages)
    app.cli.add_command(cli.amana)

    register_jwt_errors()
    app.after_request(add_headers)

    with app.app_context():
        db.create_all()
    return app


def register_jwt_errors():
    """Give token errors the same JSON shape as every other error."""

    def unauthorized(message):
        body = {"code": 401, "status": "Unauthorized", "message": message}
        return jsonify(body), 401, {"WWW-Authenticate": "Bearer"}

    jwt.unauthorized_loader(lambda reason: unauthorized("Log in first: no access token was sent."))
    jwt.invalid_token_loader(lambda reason: unauthorized("This access token is not valid."))
    jwt.expired_token_loader(
        lambda header, payload: unauthorized("This access token has expired. Refresh it or log in again.")
    )


def add_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.path.startswith("/api/"):
        # Any site may read public data. Tokens travel in a header, never in a
        # cookie, so this gives another site no access to a user's account.
        response.headers.setdefault("Access-Control-Allow-Origin", "*")
        response.headers.setdefault("Cache-Control", "no-store")
    else:
        # Swagger UI starts with an inline script and draws inline SVG icons.
        script = "'self' 'unsafe-inline'" if request.path == "/docs" else "'self'"
        response.headers.setdefault(
            "Content-Security-Policy",
            f"default-src 'self'; script-src {script}; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; frame-src blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
        )
    return response
