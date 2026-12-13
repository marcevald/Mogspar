"""Changing a User's email: the new address takes effect only once the link sent to it is opened."""

from conftest import client, clock, login, login_header, mailbox, me, register, register_and_login, verify  # noqa: F401


def change_email(client, headers, email):
    return client.post("/auth/change-email", json={"email": email}, headers=headers)


def test_change_email_mails_a_verify_link_to_the_new_address_and_keeps_the_current_one(client, mailbox):
    headers = register_and_login(client)

    resp = change_email(client, headers, "alice@new.example")

    assert resp.status_code == 200
    assert resp.json()["sent_to"] == "alice@new.example"
    assert mailbox.latest_link(to="alice@new.example").startswith("https://mogspar.test/verify-email?token=")
    assert me(client, headers)["email"] == "alice@example.com"
    assert me(client, headers)["email_verified"] is True


def test_opening_the_link_swaps_in_the_new_address_as_a_verified_email(client, mailbox):
    headers = register_and_login(client)
    change_email(client, headers, "alice@new.example")

    resp = verify(client, mailbox.latest_token(to="alice@new.example"))

    assert resp.status_code == 200
    assert me(client, headers)["email"] == "alice@new.example"
    assert me(client, headers)["email_verified"] is True
    assert login(client, "alice@new.example").status_code == 200
    assert login(client, "alice@example.com").status_code == 401


def test_an_address_another_user_has_is_refused_whatever_its_case(client, mailbox):
    headers = register_and_login(client)
    register_and_login(client, "bob", "bob@example.com")
    mails_before = len(mailbox.messages)

    resp = change_email(client, headers, "Bob@Example.com")

    assert resp.status_code == 400
    assert resp.json()["detail"] == "This email is already used by another User"
    assert len(mailbox.messages) == mails_before


def test_the_new_address_is_stored_in_lowercase(client, mailbox):
    headers = register_and_login(client)

    resp = change_email(client, headers, "Alice@New.Example")

    assert resp.json()["sent_to"] == "alice@new.example"
    verify(client, mailbox.latest_token(to="alice@new.example"))
    assert me(client, headers)["email"] == "alice@new.example"


def test_opening_the_link_is_refused_if_another_user_took_the_address_meanwhile(client, mailbox):
    alice = register_and_login(client)
    bob = register_and_login(client, "bob", "bob@example.com")
    change_email(client, alice, "shared@example.com")
    alices_token = mailbox.latest_token(to="shared@example.com")
    change_email(client, bob, "shared@example.com")
    verify(client, mailbox.latest_token(to="shared@example.com"))   # bob opens his link first

    resp = verify(client, alices_token)

    assert resp.status_code == 400
    assert resp.json()["detail"] == "This email is already used by another User"
    assert me(client, alice)["email"] == "alice@example.com"
    assert me(client, bob)["email"] == "shared@example.com"


def test_me_shows_the_pending_address_until_its_link_is_opened(client, mailbox):
    headers = register_and_login(client)
    assert me(client, headers)["pending_email"] is None

    change_email(client, headers, "alice@new.example")
    assert me(client, headers)["pending_email"] == "alice@new.example"

    verify(client, mailbox.latest_token(to="alice@new.example"))
    assert me(client, headers)["pending_email"] is None


def test_a_second_change_replaces_the_pending_address_and_its_link(client, mailbox, clock):
    headers = register_and_login(client)
    change_email(client, headers, "typo@new.exmaple")
    old_token = mailbox.latest_token(to="typo@new.exmaple")
    clock.advance(minutes=2)

    change_email(client, headers, "alice@new.example")

    assert me(client, headers)["pending_email"] == "alice@new.example"
    assert verify(client, old_token).status_code == 400
    assert me(client, headers)["email"] == "alice@example.com"


def resend(client, headers):
    return client.post("/auth/resend-verification", headers=headers)


def test_resend_with_a_pending_change_goes_to_the_pending_address(client, mailbox, clock):
    headers = register_and_login(client)
    change_email(client, headers, "alice@new.example")
    clock.advance(minutes=2)

    resp = resend(client, headers)

    assert resp.status_code == 200
    assert resp.json()["sent_to"] == "alice@new.example"
    assert len(mailbox.sent_to("alice@new.example")) == 2
    verify(client, mailbox.latest_token(to="alice@new.example"))
    assert me(client, headers)["email"] == "alice@new.example"


def test_change_email_needs_a_login(client):
    assert client.post("/auth/change-email", json={"email": "alice@new.example"}).status_code == 401


def test_change_email_shares_the_resend_limit(client, mailbox, clock):
    headers = register_and_login(client)
    assert resend(client, headers).status_code == 200
    clock.advance(seconds=30)

    resp = change_email(client, headers, "alice@new.example")

    assert resp.status_code == 429
    assert mailbox.sent_to("alice@new.example") == []
    assert me(client, headers)["pending_email"] is None

    clock.advance(seconds=31)
    assert change_email(client, headers, "alice@new.example").status_code == 200
    clock.advance(seconds=30)
    assert resend(client, headers).status_code == 429


def test_change_email_answers_502_when_mail_fails(client, mailbox, caplog):
    headers = register_and_login(client)
    mailbox.fail_sending()

    resp = change_email(client, headers, "alice@new.example")

    assert resp.status_code == 502
    assert "try again" in resp.json()["detail"].lower()
    assert "Could not send the verify link" in caplog.text


def test_a_resend_that_failed_leaves_the_pending_change_and_its_link_working(client, mailbox, clock):
    headers = register_and_login(client)
    change_email(client, headers, "alice@new.example")
    token = mailbox.latest_token(to="alice@new.example")
    clock.advance(minutes=2)
    mailbox.fail_sending()

    assert resend(client, headers).status_code == 502

    assert me(client, headers)["pending_email"] == "alice@new.example"
    assert verify(client, token).status_code == 200
    assert me(client, headers)["email"] == "alice@new.example"


def test_an_unverified_user_can_correct_a_typo_made_at_sign_up(client, mailbox):
    register(client, email="alice@exmaple.com")
    headers = login_header(client)

    resp = change_email(client, headers, "alice@example.com")

    assert resp.status_code == 200
    assert me(client, headers)["email"] == "alice@exmaple.com"
    assert me(client, headers)["pending_email"] == "alice@example.com"
    verify(client, mailbox.latest_token(to="alice@example.com"))
    assert me(client, headers)["email"] == "alice@example.com"
    assert me(client, headers)["email_verified"] is True
    assert client.get("/games", headers=headers).status_code == 200


def test_with_a_pending_change_a_password_reset_goes_to_the_current_address(client, mailbox):
    headers = register_and_login(client)
    change_email(client, headers, "alice@new.example")

    client.post("/auth/forgot-password", json={"identifier": "alice"})

    assert mailbox.latest().to == "alice@example.com"
    assert "reset-password" in mailbox.latest().link
    assert me(client, headers)["pending_email"] == "alice@new.example"


def test_changing_back_to_the_current_address_cancels_the_pending_change(client, mailbox, clock):
    headers = register_and_login(client)
    change_email(client, headers, "alice@new.example")
    pending_token = mailbox.latest_token(to="alice@new.example")
    clock.advance(minutes=2)

    resp = change_email(client, headers, "Alice@Example.com")

    assert resp.status_code == 200
    assert me(client, headers)["pending_email"] is None
    assert verify(client, pending_token).status_code == 400
    assert me(client, headers)["email"] == "alice@example.com"
