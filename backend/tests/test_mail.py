"""The mail module on its own: without a Resend API key, messages go to the log."""

import logging

import pytest

import mail
from config import settings


@pytest.fixture(autouse=True)
def mailbox():
    """Use the real `send_email` here, not the shared fake mailbox."""


def test_without_an_api_key_the_message_and_its_link_are_logged(monkeypatch, caplog):
    monkeypatch.setattr(settings, "resend_api_key", "")
    caplog.set_level(logging.INFO, logger="mogspar.mail")

    mail.send_email(
        to="alice@example.com",
        subject="Confirm your email for Møgspar",
        body="Open https://mogspar.test/verify-email?token=abc123 to confirm.",
    )

    assert "alice@example.com" in caplog.text
    assert "https://mogspar.test/verify-email?token=abc123" in caplog.text
