"""The admin page's activity list (recent logins and mails) and the log lines for them."""

import logging

from conftest import login, register, register_and_login
from test_admin import admin_header


def activity(client, headers):
    resp = client.get("/admin/activity", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_activity_is_admins_only(client):
    alice = register_and_login(client)
    assert client.get("/admin/activity", headers=alice).status_code == 403
    assert client.get("/admin/activity").status_code == 401


def test_logins_are_listed_newest_first_with_failures(client, clock):
    boss = admin_header(client)
    register_and_login(client)  # logs alice in
    clock.advance(minutes=1)
    login(client, "alice", "wrong password")
    clock.advance(minutes=1)
    login(client, "nobody", "whatever")

    logins = activity(client, boss)["logins"]

    assert [(e["username"], e["success"]) for e in logins[:3]] == [
        (None, False), ("alice", False), ("alice", True),
    ]
    assert ("boss", True) in [(e["username"], e["success"]) for e in logins]


def test_a_login_by_email_is_listed_under_the_username(client):
    boss = admin_header(client)
    register_and_login(client)
    login(client, "alice@example.com")

    assert activity(client, boss)["logins"][0]["username"] == "alice"


def test_mails_are_listed_with_purpose_address_and_whether_opened(client, clock):
    boss = admin_header(client)
    register(client)                     # a verify link to alice, not opened
    clock.advance(minutes=1)
    client.post("/auth/forgot-password", json={"identifier": "alice"})

    mails = activity(client, boss)["mails"]

    assert [(m["username"], m["purpose"], m["to"], m["opened"]) for m in mails[:2]] == [
        ("alice", "reset", "alice@example.com", False),
        ("alice", "verify", "alice@example.com", False),
    ]
    # boss's own verify link was opened by `register_and_login`
    assert ("boss", "verify", True) in [(m["username"], m["purpose"], m["opened"]) for m in mails]


def test_an_email_change_lists_the_new_address(client):
    boss = admin_header(client)
    alice = register_and_login(client)
    client.post("/auth/change-email", json={"email": "alice@new.example"}, headers=alice)

    mail = activity(client, boss)["mails"][0]
    assert (mail["to"], mail["requested"]) == ("alice@new.example", True)


def test_deleting_a_user_removes_their_logins(client):
    boss = admin_header(client)
    register_and_login(client)
    alice_id = next(u["id"] for u in client.get("/admin/users", headers=boss).json() if u["username"] == "alice")

    client.delete(f"/admin/users/{alice_id}", headers=boss)

    assert "alice" not in [e["username"] for e in activity(client, boss)["logins"]]


def test_logins_and_mails_are_logged_by_username_never_the_name_typed(client, caplog):
    caplog.set_level(logging.INFO, logger="mogspar")
    register_and_login(client)
    login(client, "alice", "wrong password")
    login(client, "my-secret-password", "whatever")

    assert "Sent a verify link to User alice" in caplog.text
    assert "Login: alice" in caplog.text
    assert "Failed login: alice" in caplog.text
    assert "Failed login: an unknown name" in caplog.text
    assert "my-secret-password" not in caplog.text
