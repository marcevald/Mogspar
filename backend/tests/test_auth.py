"""Phase 2 tests — Auth: register, login, JWT, and current-user endpoint."""

from conftest import client, register_and_login  # noqa: F401

ALICE = {"username": "alice", "email": "alice@example.com", "password": "password123", "invite_code": "invite"}


def register(client, payload=None):
    return client.post("/auth/register", json=payload or ALICE)


def login(client, username="alice", password="password123"):
    return client.post("/auth/login", data={"username": username, "password": password})


def auth_header(client):
    register(client)
    token = login(client).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------

def test_register_returns_201(client):
    assert register(client).status_code == 201


def test_register_response_shape(client):
    body = register(client).json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"
    assert "password" not in body
    assert "password_hash" not in body


def test_register_duplicate_username(client):
    register(client)
    resp = register(client)
    assert resp.status_code == 400
    assert "username" in resp.json()["detail"].lower()


def test_register_duplicate_email(client):
    register(client)
    resp = register(client, {**ALICE, "username": "alice2"})
    assert resp.status_code == 400
    assert "email" in resp.json()["detail"].lower()


def test_register_email_differing_only_in_case(client):
    register(client)
    resp = register(client, {**ALICE, "username": "alice2", "email": "Alice@Example.COM"})
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Email already registered"


def test_register_refuses_at_sign_in_username(client):
    resp = register(client, {**ALICE, "username": "alice@home"})
    assert resp.status_code == 400
    assert resp.json()["detail"] == 'Username cannot contain "@"'


def test_register_short_username(client):
    assert register(client, {**ALICE, "username": "ab"}).status_code == 422


def test_register_short_password(client):
    assert register(client, {**ALICE, "password": "short"}).status_code == 422


def test_register_invalid_email(client):
    assert register(client, {**ALICE, "email": "not-an-email"}).status_code == 422


def test_register_wrong_invite_code(client):
    resp = register(client, {**ALICE, "invite_code": "wrong"})
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

def test_login_returns_token(client):
    register(client)
    body = login(client).json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


def test_login_wrong_password(client):
    register(client)
    assert login(client, password="wrongpassword").status_code == 401


def test_login_unknown_user(client):
    assert login(client, username="nobody").status_code == 401


def test_login_with_email(client):
    register(client)
    resp = login(client, username="alice@example.com")
    assert resp.status_code == 200
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {resp.json()['access_token']}"})
    assert me.json()["username"] == "alice"


def test_login_with_email_ignores_case(client):
    register(client)
    assert login(client, username="ALICE@Example.com").status_code == 200


def test_every_failed_login_gets_the_same_error(client):
    register(client)
    failures = [
        login(client, username="nobody"),
        login(client, username="alice", password="wrongpassword"),
        login(client, username="nobody@example.com"),
        login(client, username="alice@example.com", password="wrongpassword"),
    ]
    for resp in failures:
        assert resp.status_code == 401
        assert resp.json() == {"detail": "Incorrect username, email or password"}


def test_register_stores_email_in_lowercase(client):
    register(client, {**ALICE, "username": "bob", "email": "Bob@Example.com"})
    resp = login(client, username="bob@example.com")
    assert resp.status_code == 200
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {resp.json()['access_token']}"})
    assert me.json()["email"] == "bob@example.com"


# ---------------------------------------------------------------------------
# /auth/me
# ---------------------------------------------------------------------------

def test_me_returns_current_user(client):
    resp = client.get("/auth/me", headers=auth_header(client))
    assert resp.status_code == 200
    assert resp.json()["username"] == "alice"


def test_me_requires_auth(client):
    assert client.get("/auth/me").status_code == 401


def test_me_rejects_bad_token(client):
    assert client.get("/auth/me", headers={"Authorization": "Bearer totallyinvalid"}).status_code == 401


# ---------------------------------------------------------------------------
# Token expiry
# ---------------------------------------------------------------------------

def test_access_token_expiry_matches_config(client):
    import time
    import jwt
    from config import settings
    from auth import ALGORITHM

    register(client)
    before = int(time.time())
    token = login(client).json()["access_token"]
    after = int(time.time())

    payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    expected_seconds = settings.access_token_expire_minutes * 60

    # exp should be roughly (now + expected_seconds), within the login request window + a few seconds slack
    assert before + expected_seconds - 5 <= payload["exp"] <= after + expected_seconds + 5


def test_access_token_expiry_is_24h(client):
    """Guards against accidental regression of the 24-hour session length."""
    from config import settings
    assert settings.access_token_expire_minutes == 1440
