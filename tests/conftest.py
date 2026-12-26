"""Test fixtures. Set TEST_DATABASE_URL to run the same tests on PostgreSQL."""

import io
import os
from datetime import date

import pytest
from werkzeug.security import generate_password_hash

from backend import create_app
from backend.config import database_url
from backend.extensions import db
from backend.models import User, utcnow
from backend.seed import receipt_pdf

PASSWORD = "correct horse battery"
HASH = generate_password_hash(PASSWORD)
V1 = "/api/v1"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ.get("TEST_DATABASE_URL", "sqlite://"))
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": database_url(),
            "JWT_SECRET_KEY": "test-secret-that-is-long-enough-for-hs256",
            "AGENT_CLIENT_SECRET": "agent-secret",
        }
    )
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def clock(monkeypatch):
    """Choose the date: clock("2026-03-01")."""

    def set_day(day):
        for module in ("backend.services", "backend.routes.money", "backend.routes.campaigns"):
            monkeypatch.setattr(f"{module}.today", lambda: date.fromisoformat(day))

    set_day("2026-01-15")
    return set_day


class Caller:
    """An API user: person or program, with or without a token."""

    def __init__(self, app, form=None):
        self.client = app.test_client()
        self.headers = {}
        if form:
            answer = self.client.post(f"{V1}/oauth/token", data=form)
            assert answer.status_code == 200, answer.text
            self.tokens = answer.json
            self.headers = {"Authorization": f"Bearer {answer.json['access_token']}"}

    def __getattr__(self, method):
        def call(path, **kwargs):
            return getattr(self.client, method)(V1 + path, headers=self.headers, **kwargs)

        return call


@pytest.fixture
def person(app):
    def make(email, role, approved=True):
        db.session.add(
            User(
                email=email, password_hash=HASH, display_name=email.split("@")[0], role=role,
                approved_at=utcnow() if approved else None,
            )
        )
        db.session.commit()
        return Caller(app, {"grant_type": "password", "username": email, "password": PASSWORD})

    return make


@pytest.fixture
def visitor(app):
    return Caller(app)


@pytest.fixture
def lina(person):
    return person("lina@example.com", "influencer")


@pytest.fixture
def association(person):
    return person("association@example.com", "association")


@pytest.fixture
def verifier(person):
    return person("verifier@example.com", "verifier")


@pytest.fixture
def agent(app):
    return Caller(
        app, {"grant_type": "client_credentials", "client_id": "amana-agent", "client_secret": "agent-secret"}
    )


def campaign_body(beneficiary_id, **changes):
    return {
        "beneficiary_id": beneficiary_id,
        "title": "Heating for a school",
        "donation_channel": "Bank transfer to the association",
        "goal_millimes": 3_000_000,
        "starts_on": "2026-01-10",
        "ends_on": "2026-01-31",
        "proof_deadline": "2026-02-28",
        **changes,
    }


@pytest.fixture
def draft(clock, lina, association):
    """A draft that Lina owns, with a partner association. Returns its body and code."""
    beneficiary = lina.post("/beneficiaries", json={"kind": "school", "public_label": "A school"}).json
    partner = association.get("/users/me").json
    body = campaign_body(beneficiary["id"], association_id=partner["id"])
    answer = lina.post("/campaigns", json=body)
    assert answer.status_code == 201, answer.text
    return {"body": body, "code": answer.json["code"]}


@pytest.fixture
def code(draft, lina):
    """The code of a published campaign with 1000 TND collected."""
    assert lina.put(f"/campaigns/{draft['code']}/publication").status_code == 200
    collect(lina, draft["code"], 1_000_000)
    return draft["code"]


def collect(caller, code, amount, day="2026-01-15"):
    body = {"amount_millimes": amount, "collected_on": day, "channel": "bank_transfer"}
    answer = caller.post(f"/campaigns/{code}/collections", json=body)
    assert answer.status_code == 201, answer.text
    return answer.json


def expense_body(amount=400_000, **changes):
    return {
        "amount_millimes": amount,
        "spent_on": "2026-01-15",
        "vendor": "Atlas Demo",
        "description": "Heaters",
        "category": "goods",
        "payment_method": "bank_transfer",
        **changes,
    }


def spend(caller, code, amount=400_000, **changes):
    answer = caller.post(f"/campaigns/{code}/expenses", json=expense_body(amount, **changes))
    assert answer.status_code == 201, answer.text
    return answer.json


def pdf(amount=400_000, number="A-1", day="2026-01-15", vendor="Atlas Demo"):
    return receipt_pdf(vendor, number, date.fromisoformat(day), "Heaters", amount)


def attach(caller, expense_id, content=None, public=None):
    files = {"file": (io.BytesIO(content or pdf()), "receipt.pdf")}
    if public:
        files["public_file"] = (io.BytesIO(public), "public.pdf")
    return caller.post(f"/expenses/{expense_id}/receipts", data=files)
