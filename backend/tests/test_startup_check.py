"""
Tests for startup_check.py — the check that the live Users follow the login rules
before the app touches the database. Called directly, like scripts/backup_db.py.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from conftest import client, register_and_login  # noqa: F401
from database import engine
from main import app
from startup_check import UserDataCheckFailed, check_user_data


def insert_user(username, email):
    """Put a User straight into the database, bypassing the rules register enforces."""
    with engine.connect() as conn:
        conn.execute(
            text("INSERT INTO users (username, email, password_hash, is_active) VALUES (:u, :e, 'x', 1)"),
            {"u": username, "e": email},
        )
        conn.commit()


def test_refuses_an_email_that_is_not_lowercase(client, caplog):
    insert_user("bob", "Bob@Example.com")

    with pytest.raises(UserDataCheckFailed):
        check_user_data(engine)

    assert "email" in caplog.text.lower()
    assert "lowercase" in caplog.text.lower()


def test_refuses_a_username_with_an_at_sign(client, caplog):
    insert_user("bob@home", "bob@example.com")

    with pytest.raises(UserDataCheckFailed):
        check_user_data(engine)

    assert "username" in caplog.text.lower()
    assert "@" in caplog.text
    assert "lowercase" not in caplog.text.lower()


def test_passes_when_every_user_follows_the_rules(client):
    register_and_login(client, "alice", "Alice@Example.com")
    register_and_login(client, "bob", "bob@example.com")

    check_user_data(engine)  # doesn't raise


def test_writes_nothing(client):
    insert_user("bob@home", "Bob@Example.com")

    with pytest.raises(UserDataCheckFailed):
        check_user_data(engine)

    with engine.connect() as conn:
        rows = conn.execute(text("SELECT username, email FROM users")).all()
    assert rows == [("bob@home", "Bob@Example.com")]


def test_passes_on_a_fresh_database(tmp_path):
    fresh = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")

    check_user_data(fresh)  # no users table yet: doesn't raise

    assert not inspect(fresh).has_table("users")


def test_the_app_refuses_to_start(client):
    insert_user("bob", "Bob@Example.com")

    with pytest.raises(UserDataCheckFailed):
        with TestClient(app):
            pass
