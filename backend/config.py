import os
from datetime import timedelta


def database_url():
    """Use PostgreSQL when DATABASE_URL is set, otherwise a local SQLite file."""
    url = os.environ.get("DATABASE_URL", "sqlite:///amana.db")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


class Config:
    SQLALCHEMY_DATABASE_URI = database_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)

    # The checking agent logs in as a program (OAuth 2.0 client credentials).
    AGENT_CLIENT_ID = os.environ.get("AGENT_CLIENT_ID", "amana-agent")
    AGENT_CLIENT_SECRET = os.environ.get("AGENT_CLIENT_SECRET", "")

    # A receipt is at most 2 MB; two files plus the form fields fit in 5 MB.
    MAX_FILE_BYTES = 2 * 1024 * 1024
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024

    PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
    DEMO_MODE = os.environ.get("DEMO_MODE", "0") == "1"

    API_TITLE = "Amana API"
    API_VERSION = "v1"
    OPENAPI_VERSION = "3.0.3"
    OPENAPI_URL_PREFIX = "/"
    OPENAPI_JSON_PATH = "openapi.json"
    OPENAPI_SWAGGER_UI_PATH = "/docs"
    OPENAPI_SWAGGER_UI_URL = "/static/vendor/swagger-ui/"
    API_SPEC_OPTIONS = {
        "info": {
            "description": (
                "Amana shows what happened to the money after a public figure shares a "
                "donation appeal. It never receives or holds money.\n\n"
                "**Amounts are integers in millimes** (1 TND = 1000 millimes).\n\n"
                "To try a protected endpoint: click *Authorize*, enter your email and "
                "password, then *Execute*."
            )
        },
        "components": {
            "securitySchemes": {
                "oauth2": {
                    "type": "oauth2",
                    "flows": {
                        "password": {"tokenUrl": "/api/v1/oauth/token", "scopes": {}},
                        "clientCredentials": {"tokenUrl": "/api/v1/oauth/token", "scopes": {}},
                    },
                }
            }
        },
    }
