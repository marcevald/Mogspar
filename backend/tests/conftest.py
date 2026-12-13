"""
Shared test configuration: environment setup, fixtures, and helpers.
Must be loaded before any test module imports application code.
"""

import os

# Set test environment before any app imports so config picks them up.
os.environ["DATABASE_URL"] = "sqlite:///./test_mogspar.db"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:5173"
os.environ["INVITE_CODE"] = "invite"
os.environ["TESTING"] = "1"   # disables strict rate-limit caps in auth router
os.environ["RESEND_API_KEY"] = ""   # never send real mail, whatever .env says
os.environ["APP_BASE_URL"] = "https://mogspar.test"

import re
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import clock as app_clock
import email_links
import mail
from main import app
from database import engine

# Tables in deletion order (children before parents)
_TABLES = ("email_links", "trick_results", "bids", "rounds", "game_players", "games", "players", "users")


@pytest.fixture(autouse=True)
def clean_db():
    """Wipe all rows between tests."""
    yield
    with engine.connect() as conn:
        for table in _TABLES:
            conn.execute(text(f"DELETE FROM {table}"))
        conn.commit()


@pytest.fixture(scope="session", autouse=True)
def remove_test_db():
    """Remove the SQLite test file after the full session."""
    yield
    if os.path.exists("./test_mogspar.db"):
        os.remove("./test_mogspar.db")


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# The fake mailbox
# ---------------------------------------------------------------------------

@dataclass
class SentMail:
    to: str
    subject: str
    body: str

    @property
    def link(self) -> str:
        """The one link in the message, as the User would click it."""
        found = re.findall(r"https?://\S+", self.body)
        assert len(found) == 1, f"expected one link in the message, found {found}"
        return found[0]

    @property
    def token(self) -> str:
        return parse_qs(urlparse(self.link).query)["token"][0]


class FakeMailbox:
    """Stands in for `mail.send_email`: keeps every message instead of sending it."""

    def __init__(self, monkeypatch):
        self.messages: list[SentMail] = []
        self._failing = False
        monkeypatch.setattr(mail, "send_email", self._send)
        # Forget earlier tests' requested sends: User ids are reused once the tables are wiped.
        monkeypatch.setattr(email_links, "_requested_sends", {})

    def _send(self, to: str, subject: str, body: str) -> None:
        if self._failing:
            raise mail.MailError("The fake mailbox was told to fail")
        self.messages.append(SentMail(to=to, subject=subject, body=body))

    def sent_to(self, address: str) -> list[SentMail]:
        return [m for m in self.messages if m.to == address]

    def latest(self, to: str | None = None) -> SentMail:
        """The newest message, optionally only among those sent to one address."""
        messages = self.sent_to(to) if to else self.messages
        assert messages, f"no mail was sent{f' to {to}' if to else ''}"
        return messages[-1]

    def latest_link(self, to: str | None = None) -> str:
        return self.latest(to).link

    def latest_token(self, to: str | None = None) -> str:
        return self.latest(to).token

    def fail_sending(self, failing: bool = True) -> None:
        """Make every send raise `mail.MailError`, as a Resend outage would."""
        self._failing = failing


@pytest.fixture(autouse=True)
def mailbox(monkeypatch):
    """Every test gets a fresh fake mailbox; ask for it by name to read the mail."""
    return FakeMailbox(monkeypatch)


class FakeClock:
    """Stands in for `clock.now`, the app's one clock: real time plus however far a test moved it."""

    def __init__(self, monkeypatch):
        self._offset = timedelta()
        real_now = app_clock.now
        monkeypatch.setattr(app_clock, "now", lambda: real_now() + self._offset)

    def advance(self, **delta) -> None:
        """Move the app's clock forward, e.g. `advance(hours=49)` to make a link expire."""
        self._offset += timedelta(**delta)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Every test gets the app's clock at real time; ask for `clock` by name to move it."""
    return FakeClock(monkeypatch)


def _current_mailbox() -> FakeMailbox:
    """This test's mailbox, for the helpers below.

    Found through `mail.send_email`, which the fixture replaced with the mailbox's own method:
    test files import this module as `conftest` while pytest loads it as `tests.conftest`,
    so a module-level variable here would not be shared.
    """
    return mail.send_email.__self__


# ---------------------------------------------------------------------------
# Shared helpers (plain functions, not fixtures)
# ---------------------------------------------------------------------------

PASSWORD = "password123"
ALICE = {"username": "alice", "email": "alice@example.com", "password": PASSWORD, "invite_code": "invite"}


def register(client, **fields):
    """POST /auth/register: alice, unless `fields` override some of `ALICE`. The User's email
    is not verified (the verify link waits in the fake mailbox). Returns the response."""
    return client.post("/auth/register", json={**ALICE, **fields})


def login(client, username="alice", password=PASSWORD):
    """POST /auth/login with a username or an email. Returns the response."""
    return client.post("/auth/login", data={"username": username, "password": password})


def bearer(token):
    """The Authorization header dict for a login token."""
    return {"Authorization": f"Bearer {token}"}


def login_header(client, username="alice", password=PASSWORD):
    """Log in and return the Authorization header dict."""
    return bearer(login(client, username, password).json()["access_token"])


def verify(client, token):
    """POST a verify link's token as the /verify-email page does: no login needed."""
    return client.post("/auth/verify-email", json={"token": token})


def me(client, headers):
    """GET /auth/me's body."""
    return client.get("/auth/me", headers=headers).json()


def register_and_login(client, username="alice", email="alice@example.com"):
    """Register a User, verify their email by the link in the fake mailbox, and return an
    Authorization header dict. A test that needs an unverified User uses `register` instead."""
    register(client, username=username, email=email)
    verify(client, _current_mailbox().latest_token(to=email.lower()))
    return login_header(client, username)


def disable_user(username):
    """Disable a User straight in the database: no endpoint does it (it is done by hand)."""
    with engine.connect() as conn:
        conn.execute(text("UPDATE users SET is_active = 0 WHERE username = :u"), {"u": username})
        conn.commit()


def make_active_game(client, *usernames):
    """
    Create a started 2-player game.
    First username is the GM (creator + starter); others join.
    Returns (game_code, [headers_for_each_player]).
    """
    headers = [register_and_login(client, u, f"{u}@example.com") for u in usernames]
    code = client.post("/games", headers=headers[0]).json()["code"]
    for h in headers[1:]:
        client.post(f"/games/{code}/join", headers=h)
    client.post(f"/games/{code}/start", headers=headers[0])
    return code, headers


def bid_round(client, code, round_number, alice_h, bob_h, alice_bid=1, bob_bid=1):
    """Have alice and bob place bids in round_number."""
    client.post(f"/games/{code}/rounds/{round_number}/bid", json={"bid": alice_bid}, headers=alice_h)
    client.post(f"/games/{code}/rounds/{round_number}/bid", json={"bid": bob_bid}, headers=bob_h)
