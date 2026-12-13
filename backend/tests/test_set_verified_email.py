"""
Tests for scripts/set_verified_email.py — Marc's recovery script for a User who can't
receive mail at their address. Called directly, like scripts/backup_db.py; what it did
is checked through the API.
"""

from conftest import client, login, login_header, me, register, register_and_login  # noqa: F401
from scripts.set_verified_email import main


def register_unverified(client, username, email):
    """Register a User without opening the verify link (`register_and_login` opens it)."""
    register(client, username=username, email=email)
    return login_header(client, username)


def test_sets_the_email_lowercased_and_marks_it_verified(client, capsys):
    bob_h = register_unverified(client, "bob", "bob@example.org")
    assert me(client, bob_h)["email_verified"] is False

    assert main(["bob", "Bob@Example.COM"]) == 0

    assert me(client, bob_h)["email"] == "bob@example.com"
    assert me(client, bob_h)["email_verified"] is True
    assert login(client, "bob@example.com").status_code == 200
    assert login(client, "bob@example.org").status_code == 401
    assert "bob@example.com" in capsys.readouterr().out


def test_refuses_an_email_another_user_has(client, capsys):
    alice_h = register_and_login(client, "alice", "alice@example.com")
    bob_h = register_unverified(client, "bob", "bob@example.com")

    assert main(["bob", "Alice@Example.com"]) == 1

    err = capsys.readouterr().err
    assert "alice@example.com" in err
    assert "already" in err.lower()
    assert me(client, bob_h)["email"] == "bob@example.com"
    assert me(client, bob_h)["email_verified"] is False
    assert me(client, alice_h)["email"] == "alice@example.com"


def test_refuses_an_unknown_username(client, capsys):
    bob_h = register_and_login(client, "bob", "bob@example.com")

    assert main(["carol", "carol@example.com"]) == 1

    err = capsys.readouterr().err
    assert "carol" in err
    assert "no user" in err.lower()
    assert login(client, "carol@example.com").status_code == 401
    assert me(client, bob_h)["email"] == "bob@example.com"


def test_refuses_something_that_is_not_an_email(client, capsys):
    bob_h = register_unverified(client, "bob", "bob@example.com")

    assert main(["bob", "bob.example.com"]) == 1

    assert "not an email" in capsys.readouterr().err.lower()
    assert me(client, bob_h)["email"] == "bob@example.com"
    assert me(client, bob_h)["email_verified"] is False
