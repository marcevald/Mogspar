"""Verifying a User's email by the link sent to it."""

import subprocess
import sys

from sqlalchemy import text

from conftest import client, clock, login_header, mailbox, register, verify  # noqa: F401
from database import engine


def test_register_sends_a_verify_link_to_the_new_users_email(client, mailbox):
    resp = register(client)

    assert resp.status_code == 201
    assert resp.json()["access_token"]
    message = mailbox.latest(to="alice@example.com")
    assert message.link.startswith("https://mogspar.test/verify-email?token=")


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


def test_a_verify_link_still_works_just_before_it_expires(client, mailbox, clock):
    register(client)
    clock.advance(hours=47, minutes=59)

    assert verify(client, mailbox.latest_token()).status_code == 200


def test_an_expired_verify_link_is_refused(client, mailbox, clock):
    register(client)
    clock.advance(hours=48, minutes=1)

    resp = verify(client, mailbox.latest_token())

    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"]
    assert client.get("/auth/me", headers=login_header(client)).json()["email_verified"] is False


def resend(client, headers):
    """Ask for a new verify link, as the Resend button does."""
    return client.post("/auth/resend-verification", headers=headers)


def test_resend_mails_a_new_verify_link_to_the_users_address(client, mailbox):
    register(client)
    headers = login_header(client)

    resp = resend(client, headers)

    assert resp.status_code == 200
    assert len(mailbox.sent_to("alice@example.com")) == 2
    assert verify(client, mailbox.latest_token(to="alice@example.com")).status_code == 200
    assert client.get("/games", headers=headers).status_code == 200


def test_resend_needs_a_login(client):
    assert client.post("/auth/resend-verification").status_code == 401


def test_a_new_verify_link_makes_the_older_one_stop_working(client, mailbox):
    register(client)
    old_token = mailbox.latest_token()
    resend(client, login_header(client))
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
    # Not observable through the API, so this one reads the table (docs/agents/testing.md)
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


def test_resend_answers_502_and_logs_when_mail_fails(client, mailbox, caplog):
    register(client)
    headers = login_header(client)
    mailbox.fail_sending()

    resp = resend(client, headers)

    assert resp.status_code == 502
    assert "try again" in resp.json()["detail"].lower()
    assert "Could not send the verify link" in caplog.text


# ---------------------------------------------------------------------------
# Resend is rate-limited per User: about 1 a minute and 5 an hour
# ---------------------------------------------------------------------------

def test_a_second_resend_within_a_minute_is_refused(client, mailbox, clock):
    register(client)
    headers = login_header(client)
    assert resend(client, headers).status_code == 200
    clock.advance(seconds=30)

    resp = resend(client, headers)

    assert resp.status_code == 429
    assert "wait" in resp.json()["detail"].lower()
    assert len(mailbox.sent_to("alice@example.com")) == 2   # the one from registering, and one resend


def test_resend_works_again_after_a_minute(client, mailbox, clock):
    register(client)
    headers = login_header(client)
    resend(client, headers)
    clock.advance(seconds=61)

    assert resend(client, headers).status_code == 200


def test_a_sixth_resend_within_an_hour_is_refused_until_the_hour_is_up(client, mailbox, clock):
    register(client)
    headers = login_header(client)
    for _ in range(5):
        assert resend(client, headers).status_code == 200
        clock.advance(minutes=2)

    assert resend(client, headers).status_code == 429

    clock.advance(minutes=51)   # the first resend is now more than an hour ago
    assert resend(client, headers).status_code == 200


def test_the_limit_is_per_user(client, mailbox):
    register(client)
    register(client, username="bob", email="bob@example.com")
    resend(client, login_header(client, "alice"))

    assert resend(client, login_header(client, "bob")).status_code == 200


def resend_in_another_worker(username):
    """Ask for a new verify link from a separate Python process on the same database, as the
    second uvicorn worker in production would. Returns the status code."""
    script = (
        "from fastapi.testclient import TestClient\n"
        "from main import app\n"
        "c = TestClient(app)\n"
        f"t = c.post('/auth/login', data={{'username': {username!r}, 'password': 'password123'}}).json()['access_token']\n"
        "print(c.post('/auth/resend-verification', headers={'Authorization': 'Bearer ' + t}).status_code)\n"
    )
    # Inherits conftest's environment (the test database, no Resend key: the mail is only logged)
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    return int(done.stdout.split()[-1])


def test_the_limit_holds_across_workers(client, mailbox):
    register(client)
    assert resend_in_another_worker("alice") == 200

    resp = resend(client, login_header(client))

    assert resp.status_code == 429
    assert len(mailbox.sent_to("alice@example.com")) == 1   # only registering's; the other worker's was logged


def test_a_resend_that_failed_to_send_does_not_count(client, mailbox):
    register(client)
    headers = login_header(client)
    mailbox.fail_sending()
    assert resend(client, headers).status_code == 502
    mailbox.fail_sending(False)

    assert resend(client, headers).status_code == 200


# `verify_link_sent` on /auth/me: whether a working verify link is out, so the "check your
# email" screen doesn't claim a mail was sent to a User who never got one (a User from before
# verification existed, or one whose mail failed at sign-up).

def test_a_user_whose_sign_up_mail_failed_has_no_verify_link_out(client, mailbox):
    mailbox.fail_sending()
    register(client)
    mailbox.fail_sending(False)

    me = client.get("/auth/me", headers=login_header(client)).json()

    assert me["email_verified"] is False
    assert me["verify_link_sent"] is False


def test_a_new_user_has_a_verify_link_out(client):
    register(client)
    me = client.get("/auth/me", headers=login_header(client)).json()
    assert me["verify_link_sent"] is True


def test_resend_puts_a_verify_link_out(client, mailbox):
    mailbox.fail_sending()
    register(client)
    mailbox.fail_sending(False)
    headers = login_header(client)

    client.post("/auth/resend-verification", headers=headers)

    assert client.get("/auth/me", headers=headers).json()["verify_link_sent"] is True


def test_an_expired_verify_link_is_not_out(client, clock):
    register(client)
    clock.advance(days=3)
    me = client.get("/auth/me", headers=login_header(client)).json()
    assert me["verify_link_sent"] is False
