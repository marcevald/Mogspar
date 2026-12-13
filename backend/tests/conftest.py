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
    """Stands in for `mail.send_email`: keeps every message instead of sending it.

    Also owns the clock that one-time email links are checked against, so a test
    can make a link expire with `advance_clock(hours=...)` instead of sleeping.
    """

    def __init__(self, monkeypatch):
        self.messages: list[SentMail] = []
        self._failing = False
        self._clock_offset = timedelta()
        monkeypatch.setattr(mail, "send_email", self._send)
        real_now = email_links.now
        monkeypatch.setattr(email_links, "now", lambda: real_now() + self._clock_offset)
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

    def advance_clock(self, **delta) -> None:
        """Move the email links' clock forward, e.g. `advance_clock(hours=49)`."""
        self._clock_offset += timedelta(**delta)


@pytest.fixture(autouse=True)
def mailbox(monkeypatch):
    """Every test gets a fresh fake mailbox; ask for it by name to read the mail."""
    return FakeMailbox(monkeypatch)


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

def register_and_login(client, username="alice", email="alice@example.com"):
    """Register a User, verify their email by the link in the fake mailbox, and return an
    Authorization header dict. A test that needs an unverified User registers without this."""
    client.post("/auth/register", json={
        "username": username,
        "email": email,
        "password": "password123",
        "invite_code": "invite",
    })
    client.post("/auth/verify-email", json={"token": _current_mailbox().latest_token(to=email.lower())})
    resp = client.post("/auth/login", data={"username": username, "password": "password123"})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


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
