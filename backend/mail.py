"""Sending email: one plain-text message to one address.

With `RESEND_API_KEY` set, the message goes through Resend's HTTP API. Without it (dev and
tests) the message, link included, is written to the log instead, so no real mail is sent.
"""

import logging

import httpx

from config import settings

logger = logging.getLogger("mogspar.mail")

_RESEND_URL = "https://api.resend.com/emails"


class MailError(Exception):
    """The message could not be sent."""


def send_email(to: str, subject: str, body: str) -> None:
    """Send a plain-text message to one address. Raises `MailError` if it can't be sent."""
    if not settings.resend_api_key:
        logger.warning("Mail not sent (no RESEND_API_KEY). To: %s | Subject: %s\n%s", to, subject, body)
        return

    try:
        resp = httpx.post(
            _RESEND_URL,
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={"from": settings.mail_from, "to": [to], "subject": subject, "text": body},
            timeout=10,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise MailError(f"Resend refused or could not be reached: {exc}") from exc
