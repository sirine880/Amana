from datetime import timedelta

from conftest import PASSWORD, V1, Caller

NEW = {"email": "New@Example.com", "password": PASSWORD, "display_name": "New", "role": "influencer"}


def login(client, **form):
    return client.post(f"{V1}/oauth/token", data=form)


def test_register_then_log_in(app, visitor):
    answer = visitor.post("/users", json=NEW)
    assert answer.status_code == 201
    assert answer.json["approved"] is False
    assert "password" not in answer.text
    me = Caller(app, {"grant_type": "password", "username": "new@example.com", "password": PASSWORD})
    assert me.get("/users/me").json["email"] == "new@example.com"
    assert visitor.post("/users", json=NEW).status_code == 409


def test_nobody_can_register_as_verifier(visitor):
    assert visitor.post("/users", json={**NEW, "role": "verifier"}).status_code == 422


def test_bad_registration_names_the_fields(visitor):
    answer = visitor.post("/users", json={**NEW, "email": "nope", "password": "short"})
    assert answer.status_code == 422
    assert set(answer.json["errors"]["json"]) == {"email", "password"}


def test_wrong_password_and_unknown_email_look_the_same(app, lina):
    client = app.test_client()
    wrong = login(client, grant_type="password", username="lina@example.com", password="x")
    unknown = login(client, grant_type="password", username="nobody@example.com", password="x")
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json == unknown.json
    assert wrong.json["error"] == "invalid_grant"


def test_refresh_token_gives_a_new_access_token(app, lina):
    client = app.test_client()
    answer = login(client, grant_type="refresh_token", refresh_token=lina.tokens["refresh_token"])
    assert answer.status_code == 200
    headers = {"Authorization": f"Bearer {answer.json['access_token']}"}
    assert client.get(f"{V1}/users/me", headers=headers).status_code == 200


def test_tokens_are_not_interchangeable(app, lina):
    client = app.test_client()
    assert login(client, grant_type="refresh_token", refresh_token=lina.tokens["access_token"]).status_code == 400
    headers = {"Authorization": f"Bearer {lina.tokens['refresh_token']}"}
    assert client.get(f"{V1}/users/me", headers=headers).status_code == 401


def test_missing_altered_and_expired_tokens_get_401(app, visitor, lina):
    assert visitor.get("/users/me").status_code == 401
    head, payload, signature = lina.tokens["access_token"].split(".")
    altered = {"Authorization": f"Bearer {head}.{payload}.{signature[::-1]}"}
    assert app.test_client().get(f"{V1}/users/me", headers=altered).status_code == 401
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(seconds=-1)
    old = Caller(app, {"grant_type": "password", "username": "lina@example.com", "password": PASSWORD})
    answer = old.get("/users/me")
    assert answer.status_code == 401
    assert "expired" in answer.json["message"]


def test_agent_needs_its_secret(app):
    client = app.test_client()
    answer = login(client, grant_type="client_credentials", client_id="amana-agent", client_secret="wrong")
    assert answer.status_code == 401
    app.config["AGENT_CLIENT_SECRET"] = ""
    answer = login(client, grant_type="client_credentials", client_id="amana-agent", client_secret="")
    assert answer.status_code == 401


def test_only_a_verifier_approves_accounts(person, verifier):
    newcomer = person("newcomer@example.com", "influencer", approved=False)
    user_id = newcomer.get("/users/me").json["id"]
    assert newcomer.put(f"/users/{user_id}/approval").status_code == 403
    assert [u["id"] for u in verifier.get("/users?approved=false").json] == [user_id]
    assert verifier.put(f"/users/{user_id}/approval").json["approved"] is True
    assert newcomer.get("/users/me").json["approved"] is True
    assert verifier.delete(f"/users/{user_id}/approval").status_code == 204
    assert newcomer.get("/users/me").json["approved"] is False
