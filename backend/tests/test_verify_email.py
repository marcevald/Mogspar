"""Verifying a User's email by the link sent to it."""

from conftest import client, mailbox  # noqa: F401

ALICE = {"username": "alice", "email": "alice@example.com", "password": "password123", "invite_code": "invite"}


def register(client, payload=None):
    return client.post("/auth/register", json=payload or ALICE)


def test_register_sends_a_verify_link_to_the_new_users_email(client, mailbox):
    resp = register(client)

    assert resp.status_code == 201
    assert resp.json()["access_token"]
    message = mailbox.latest(to="alice@example.com")
    assert message.link.startswith("https://mogspar.test/verify-email?token=")


def login_header(client, username="alice"):
    token = client.post("/auth/login", data={"username": username, "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def verify(client, token):
    """POST the token as the /verify-email page does: no login needed."""
    return client.post("/auth/verify-email", json={"token": token})


def test_a_new_user_is_not_verified(client):
    register(client)
    me = client.get("/auth/me", headers=login_header(client)).json()
    assert me["email_verified"] is False


def test_opening_the_verify_link_marks_the_email_verified(client, mailbox):
    register(client)

    resp = verify(client, mailbox.latest_token(to="alice@example.com"))

    assert resp.status_code == 200
    me = client.get("/auth/me", headers=login_header(client)).json()
    assert me["email_verified"] is True


def test_an_unknown_token_is_refused(client):
    register(client)

    resp = verify(client, "not-a-real-token")

    assert resp.status_code == 400
    assert "not valid" in resp.json()["detail"]
    assert client.get("/auth/me", headers=login_header(client)).json()["email_verified"] is False


def test_a_link_works_only_once(client, mailbox):
    register(client)
    token = mailbox.latest_token()
    verify(client, token)

    resp = verify(client, token)

    assert resp.status_code == 400
    assert "already been used" in resp.json()["detail"]


def test_a_verify_link_still_works_just_before_it_expires(client, mailbox):
    register(client)
    mailbox.advance_clock(hours=47, minutes=59)

    assert verify(client, mailbox.latest_token()).status_code == 200


def test_an_expired_verify_link_is_refused(client, mailbox):
    register(client)
    mailbox.advance_clock(hours=48, minutes=1)

    resp = verify(client, mailbox.latest_token())

    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"]
    assert client.get("/auth/me", headers=login_header(client)).json()["email_verified"] is False


def send_another_verify_link(username="alice"):
    """Send a fresh verify link the way the coming Resend button will.

    There is no endpoint for this yet, so the mail code is called directly.
    """
    import email_links
    from database import SessionLocal
    from models import User

    with SessionLocal() as db:
        user = db.query(User).filter(User.username == username).one()
        email_links.send_verify_link(db, user)


def test_a_new_verify_link_makes_the_older_one_stop_working(client, mailbox):
    register(client)
    old_token = mailbox.latest_token()
    send_another_verify_link()
    new_token = mailbox.latest_token()

    assert new_token != old_token
    assert verify(client, old_token).status_code == 400
    assert verify(client, new_token).status_code == 200


def test_registration_succeeds_and_logs_the_error_when_mail_fails(client, mailbox, caplog):
    mailbox.fail_sending()

    resp = register(client)

    assert resp.status_code == 201
    assert resp.json()["access_token"]
    assert mailbox.messages == []
    assert "Could not send the verify link" in caplog.text


def test_only_a_hash_of_the_token_is_stored(client, mailbox):
    from sqlalchemy import text
    from database import engine

    register(client)
    token = mailbox.latest_token()

    with engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM email_links")).fetchall()
    assert len(rows) == 1
    assert all(token not in str(value) for value in rows[0])


# ---------------------------------------------------------------------------
# An unverified User is blocked until they verify
# ---------------------------------------------------------------------------

def test_an_unverified_user_is_refused_by_protected_endpoints(client):
    register(client)
    headers = login_header(client)

    for method, path in [("GET", "/games"), ("POST", "/games"), ("GET", "/stats/me"), ("GET", "/players")]:
        resp = client.request(method, path, headers=headers)
        assert resp.status_code == 403, path
        assert resp.json()["detail"] == "Email not verified"


def test_after_opening_the_link_the_user_gets_in(client, mailbox):
    register(client)
    headers = login_header(client)
    assert client.get("/games", headers=headers).status_code == 403

    verify(client, mailbox.latest_token())

    assert client.get("/games", headers=headers).status_code == 200


def test_an_unverified_user_can_still_see_who_they_are(client):
    register(client)

    resp = client.get("/auth/me", headers=login_header(client))

    assert resp.status_code == 200
    assert resp.json()["email"] == "alice@example.com"
    assert resp.json()["email_verified"] is False
