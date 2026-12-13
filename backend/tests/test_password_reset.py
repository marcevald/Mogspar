"""Resetting a forgotten password by a link sent to the User's email."""

from conftest import bearer, client, clock, disable_user, login, login_header, mailbox, register  # noqa: F401

NEW_PASSWORD = "new-password-456"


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


def test_a_disabled_user_gets_no_reset_link(client, mailbox):
    register(client)
    mails_before = len(mailbox.messages)
    disable_user("alice")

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


def reset(client, token, new_password=NEW_PASSWORD):
    """POST the token as the /reset-password page does: no login needed."""
    return client.post("/auth/reset-password", json={"token": token, "new_password": new_password})


def test_opening_the_reset_link_sets_the_new_password_and_logs_the_user_in(client, mailbox):
    register(client)
    forgot(client, "alice")

    resp = reset(client, mailbox.latest_token(to="alice@example.com"))

    assert resp.status_code == 200
    assert client.get("/auth/me", headers=bearer(resp.json()["access_token"])).json()["username"] == "alice"
    assert login(client, password=NEW_PASSWORD).status_code == 200
    assert login(client).status_code == 401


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
    assert login(client, password=NEW_PASSWORD).status_code == 200


def test_a_reset_link_expires_after_an_hour(client, mailbox, clock):
    register(client)
    forgot(client, "alice")
    clock.advance(minutes=61)

    resp = reset(client, mailbox.latest_token())

    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"]
    assert login(client).status_code == 200


def test_a_reset_link_still_works_within_the_hour(client, mailbox, clock):
    register(client)
    forgot(client, "alice")
    clock.advance(minutes=59)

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
    assert login(client).status_code == 200


def test_a_user_disabled_after_asking_cannot_reset(client, mailbox):
    register(client)
    forgot(client, "alice")
    disable_user("alice")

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
    from_register = bearer(register(client).json()["access_token"])
    from_login = bearer(login(client).json()["access_token"])
    forgot(client, "alice")

    new_token = reset(client, mailbox.latest_token()).json()["access_token"]

    assert client.get("/auth/me", headers=from_register).status_code == 401
    assert client.get("/auth/me", headers=from_login).status_code == 401
    assert client.get("/auth/me", headers=bearer(new_token)).status_code == 200
    assert client.get("/auth/me", headers=bearer(login(client, password=NEW_PASSWORD).json()["access_token"])).status_code == 200


def test_a_token_from_just_before_a_reset_is_refused_even_within_the_same_second(client, mailbox):
    # Two resets well within one second: the first reset's token is from before the second.
    register(client)
    forgot(client, "alice")
    first = reset(client, mailbox.latest_token(), "first-password-1").json()["access_token"]
    forgot(client, "alice")

    second = reset(client, mailbox.latest_token(), "second-password-2").json()["access_token"]

    assert client.get("/auth/me", headers=bearer(first)).status_code == 401
    assert client.get("/auth/me", headers=bearer(second)).status_code == 200


def test_tokens_follow_the_app_clock_after_a_reset(client, mailbox, clock):
    # A login token's issue time and the reset's time come from the same clock, so moving
    # it neither lets a token from before the reset through nor refuses one from after.
    register(client)
    before_reset = login_header(client)
    clock.advance(hours=2)
    forgot(client, "alice")
    from_reset = bearer(reset(client, mailbox.latest_token()).json()["access_token"])
    clock.advance(minutes=5)

    from_login = login_header(client, password=NEW_PASSWORD)

    assert client.get("/auth/me", headers=before_reset).status_code == 401
    assert client.get("/auth/me", headers=from_reset).status_code == 200
    assert client.get("/auth/me", headers=from_login).status_code == 200
