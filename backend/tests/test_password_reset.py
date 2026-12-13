"""Resetting a forgotten password by a link sent to the User's email."""

from sqlalchemy import text

from conftest import client, mailbox  # noqa: F401
from database import engine

ALICE = {"username": "alice", "email": "alice@example.com", "password": "password123", "invite_code": "invite"}


def register(client):
    resp = client.post("/auth/register", json=ALICE)
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def forgot(client, identifier):
    return client.post("/auth/forgot-password", json={"identifier": identifier})


def test_forgot_password_mails_a_reset_link_to_the_users_email(client, mailbox):
    register(client)

    resp = forgot(client, "alice")

    assert resp.status_code == 200
    assert mailbox.latest_link(to="alice@example.com").startswith("https://mogspar.test/reset-password?token=")


def test_forgot_password_takes_an_email_in_any_case(client, mailbox):
    register(client)

    forgot(client, "Alice@Example.com")

    assert mailbox.latest(to="alice@example.com").link.startswith("https://mogspar.test/reset-password?token=")


def test_forgot_password_gives_the_same_reply_whether_or_not_an_account_matches(client, mailbox):
    register(client)
    mails_before = len(mailbox.messages)

    known = forgot(client, "alice")
    unknown = forgot(client, "nobody@example.com")

    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()
    assert len(mailbox.messages) == mails_before + 1  # only alice's


def disable(username):
    """No endpoint disables a User; it is done by hand in the database."""
    with engine.connect() as conn:
        conn.execute(text("UPDATE users SET is_active = 0 WHERE username = :u"), {"u": username})
        conn.commit()


def test_a_disabled_user_gets_no_reset_link(client, mailbox):
    register(client)
    mails_before = len(mailbox.messages)
    disable("alice")

    resp = forgot(client, "alice")

    assert resp.status_code == 200
    assert resp.json() == forgot(client, "nobody").json()
    assert len(mailbox.messages) == mails_before


def test_a_failed_send_is_logged_and_the_reply_is_the_usual_one(client, mailbox, caplog):
    register(client)
    usual = forgot(client, "nobody").json()
    mailbox.fail_sending()

    resp = forgot(client, "alice")

    assert resp.status_code == 200
    assert resp.json() == usual
    assert "Could not send the reset link" in caplog.text


def reset(client, token, new_password="new-password-456"):
    """POST the token as the /reset-password page does: no login needed."""
    return client.post("/auth/reset-password", json={"token": token, "new_password": new_password})


def login(client, identifier="alice", password="new-password-456"):
    return client.post("/auth/login", data={"username": identifier, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_opening_the_reset_link_sets_the_new_password_and_logs_the_user_in(client, mailbox):
    register(client)
    forgot(client, "alice")

    resp = reset(client, mailbox.latest_token(to="alice@example.com"))

    assert resp.status_code == 200
    assert client.get("/auth/me", headers=bearer(resp.json()["access_token"])).json()["username"] == "alice"
    assert login(client).status_code == 200
    assert login(client, password="password123").status_code == 401


def test_a_reset_marks_an_unverified_email_verified(client, mailbox):
    register(client)
    forgot(client, "alice")

    new_token = reset(client, mailbox.latest_token()).json()["access_token"]

    assert client.get("/auth/me", headers=bearer(new_token)).json()["email_verified"] is True


def test_a_reset_link_works_only_once(client, mailbox):
    register(client)
    forgot(client, "alice")
    token = mailbox.latest_token()
    reset(client, token)

    again = reset(client, token, "another-password-789")

    assert again.status_code == 400
    assert "already been used" in again.json()["detail"]
    assert login(client).status_code == 200


def test_a_reset_link_expires_after_an_hour(client, mailbox):
    register(client)
    forgot(client, "alice")
    mailbox.advance_clock(minutes=61)

    resp = reset(client, mailbox.latest_token())

    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"]
    assert login(client, password="password123").status_code == 200


def test_a_reset_link_still_works_within_the_hour(client, mailbox):
    register(client)
    forgot(client, "alice")
    mailbox.advance_clock(minutes=59)

    assert reset(client, mailbox.latest_token()).status_code == 200


def test_an_unknown_reset_token_is_refused(client):
    register(client)

    resp = reset(client, "not-a-real-token")

    assert resp.status_code == 400
    assert "not valid" in resp.json()["detail"]


def test_a_verify_link_does_not_reset_a_password(client, mailbox):
    register(client)
    verify_token = mailbox.latest_token(to="alice@example.com")  # sent on register

    resp = reset(client, verify_token)

    assert resp.status_code == 400
    assert login(client, password="password123").status_code == 200


def test_a_user_disabled_after_asking_cannot_reset(client, mailbox):
    register(client)
    forgot(client, "alice")
    disable("alice")

    resp = reset(client, mailbox.latest_token())

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Account is disabled"


def test_the_new_password_follows_the_usual_rules(client, mailbox):
    register(client)
    forgot(client, "alice")
    token = mailbox.latest_token()

    too_short = reset(client, token, "short")

    assert too_short.status_code == 422
    assert reset(client, token).status_code == 200  # the link wasn't used up


def test_login_tokens_issued_before_the_reset_are_refused(client, mailbox):
    from_register = register(client)
    from_login = bearer(login(client, password="password123").json()["access_token"])
    forgot(client, "alice")

    new_token = reset(client, mailbox.latest_token()).json()["access_token"]

    assert client.get("/auth/me", headers=from_register).status_code == 401
    assert client.get("/auth/me", headers=from_login).status_code == 401
    assert client.get("/auth/me", headers=bearer(new_token)).status_code == 200
    assert client.get("/auth/me", headers=bearer(login(client).json()["access_token"])).status_code == 200


def test_a_token_from_just_before_a_reset_is_refused_even_within_the_same_second(client, mailbox):
    # Two resets well within one second: the first reset's token is from before the second.
    register(client)
    forgot(client, "alice")
    first = reset(client, mailbox.latest_token(), "first-password-1").json()["access_token"]
    forgot(client, "alice")

    second = reset(client, mailbox.latest_token(), "second-password-2").json()["access_token"]

    assert client.get("/auth/me", headers=bearer(first)).status_code == 401
    assert client.get("/auth/me", headers=bearer(second)).status_code == 200
