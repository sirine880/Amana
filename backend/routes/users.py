"""Accounts and login."""

import hmac

from flask import current_app, jsonify
from flask_jwt_extended import create_access_token, create_refresh_token, decode_token
from flask_smorest import Blueprint, abort
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import User, utcnow
from ..schemas import PublicUserSchema, RegisterSchema, TokenRequestSchema, TokenSchema, UserQuerySchema, UserSchema
from ..services import current_user, login_required

blp = Blueprint("accounts", __name__, description="Create an account and get a token")
TOKEN_NEEDED = [{"oauth2": []}]

# Checked when the email is unknown, so the answer takes the same time either way.
DUMMY_HASH = generate_password_hash("no such account")


@blp.post("/users")
@blp.arguments(RegisterSchema)
@blp.response(201, UserSchema)
@blp.alt_response(409, description="The email is already used")
def register(data):
    """Create an influencer or association account

    The account can prepare drafts at once. A verifier must approve it before it
    can publish a campaign or confirm money.
    """
    user = User(
        email=data["email"].lower(),
        password_hash=generate_password_hash(data["password"]),
        display_name=data["display_name"].strip(),
        role=data["role"],
        public_profile_url=data.get("public_profile_url"),
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, message="An account with this email already exists.")
    return user


def oauth_error(code, description, status=400):
    """OAuth 2.0 defines its own error format (RFC 6749, section 5.2)."""
    return jsonify(error=code, error_description=description), status


@blp.post("/oauth/token")
@blp.arguments(TokenRequestSchema, location="form")
@blp.response(200, TokenSchema)
@blp.alt_response(400, description="Wrong credentials")
def token(data):
    """Get an access token

    Send form fields, not JSON.
    `password`: a person logs in with `username` (the email) and `password`.
    `refresh_token`: get a new access token without typing the password again.
    `client_credentials`: a program, such as the checking agent, logs in as itself.
    """
    grant = data["grant_type"]
    expires = current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    answer = {"token_type": "Bearer", "expires_in": int(expires.total_seconds())}

    if grant == "client_credentials":
        client_id = current_app.config["AGENT_CLIENT_ID"]
        secret = current_app.config["AGENT_CLIENT_SECRET"]
        good_id = hmac.compare_digest(data.get("client_id", "").encode(), client_id.encode())
        good_secret = hmac.compare_digest(data.get("client_secret", "").encode(), secret.encode())
        if not (secret and good_id and good_secret):
            return oauth_error("invalid_client", "Unknown client or wrong secret.", 401)
        answer["access_token"] = create_access_token(client_id, additional_claims={"role": "agent"})
        return answer

    if grant == "password":
        user = db.session.scalar(select(User).where(User.email == data.get("username", "").lower()))
        valid = check_password_hash(user.password_hash if user else DUMMY_HASH, data.get("password", ""))
        if not (user and valid):
            return oauth_error("invalid_grant", "Wrong email or password.")
        answer["refresh_token"] = create_refresh_token(str(user.id))
    else:
        user = user_from_refresh_token(data.get("refresh_token", ""))
        if user is None:
            return oauth_error("invalid_grant", "This refresh token is not valid any more.")

    answer["access_token"] = create_access_token(str(user.id), additional_claims={"role": user.role})
    return answer


def user_from_refresh_token(value):
    try:
        claims = decode_token(value)
    except Exception:  # expired, altered or not a token: all mean "log in again"
        return None
    if claims.get("type") != "refresh":
        return None
    return db.session.get(User, int(claims["sub"]))


@blp.get("/users/me")
@login_required("influencer", "association", "verifier")
@blp.response(200, UserSchema)
@blp.doc(security=TOKEN_NEEDED)
def me():
    """Show my account"""
    return current_user()


@blp.get("/users")
@login_required("verifier")
@blp.arguments(UserQuerySchema, location="query")
@blp.response(200, UserSchema(many=True))
@blp.doc(security=TOKEN_NEEDED)
def list_users(filters):
    """List accounts (verifier)"""
    query = select(User).where(User.role != "verifier").order_by(User.id)
    if "approved" in filters:
        query = query.where(User.approved_at.isnot(None) if filters["approved"] else User.approved_at.is_(None))
    return db.session.scalars(query).all()


@blp.put("/users/<int:user_id>/approval")
@login_required("verifier")
@blp.response(200, UserSchema)
@blp.doc(security=TOKEN_NEEDED)
def approve(user_id):
    """Approve an account after checking who is behind it (verifier)"""
    user = db.session.get(User, user_id) or abort(404, message="Account not found.")
    user.approved_at = user.approved_at or utcnow()
    db.session.commit()
    return user


@blp.delete("/users/<int:user_id>/approval")
@login_required("verifier")
@blp.response(204)
@blp.doc(security=TOKEN_NEEDED)
def withdraw_approval(user_id):
    """Withdraw an approval (verifier)"""
    user = db.session.get(User, user_id) or abort(404, message="Account not found.")
    if user.role == "verifier":
        abort(409, message="A verifier account is managed from the command line.")
    user.approved_at = None
    db.session.commit()


@blp.get("/associations")
@blp.response(200, PublicUserSchema(many=True))
def list_associations():
    """List approved associations"""
    return db.session.scalars(
        select(User).where(User.role == "association", User.approved_at.isnot(None)).order_by(User.display_name)
    ).all()
