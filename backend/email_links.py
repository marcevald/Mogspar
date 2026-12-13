"""One-time email links: the verify link that proves a Verified email, and the reset link.

A link carries a long random token; only its SHA-256 hash is stored. A link works while it is
unused and unexpired, and sending a new link of a purpose makes the User's older unused links
of that purpose stop working.
"""

import hashlib
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

import mail
from config import settings
from models import EmailLink, EmailLinkPurpose, User

VERIFY_LINK_LIFETIME = timedelta(hours=48)
RESET_LINK_LIFETIME = timedelta(hours=1)


class InvalidLink(Exception):
    """The link is unknown, already used or expired. The message is fit to show the User."""


class TooManySends(Exception):
    """The User asked for links too often. The message is fit to show the User."""


# Links a User asks for (Resend, and a changed email) count together, per User.
REQUESTED_SEND_LIMITS = (
    (timedelta(minutes=1), 1, "An email was sent less than a minute ago. Please wait a minute and try again."),
    (timedelta(hours=1), 5, "You have asked for 5 emails in the last hour. Please wait a while and try again."),
)
_requested_sends: dict[int, list[datetime]] = {}   # user id → when their requested links went out


@contextmanager
def requested_send(user: User):
    """Wrap sending a link the User asked for, to hold them to `REQUESTED_SEND_LIMITS`.

    Raises `TooManySends` before the send if the User is over a limit. Only a send that
    succeeds is counted, so a User whose mail failed can try again straight away.
    Kept in memory: a restart forgets it, as it does the login rate limits.
    """
    started = now()
    longest = max(window for window, _, _ in REQUESTED_SEND_LIMITS)
    recent = [t for t in _requested_sends.get(user.id, []) if t > started - longest]
    for window, most, message in REQUESTED_SEND_LIMITS:
        if sum(t > started - window for t in recent) >= most:
            raise TooManySends(message)
    yield
    _requested_sends[user.id] = recent + [started]


def now() -> datetime:
    """The current time in UTC, naive like the other datetimes in the database.

    The tests' fake mailbox moves this clock to make links expire.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _create(db: Session, user: User, purpose: EmailLinkPurpose, lifetime: timedelta,
            new_email: str | None = None) -> str:
    """Store a new link (superseding the User's older unused ones of this purpose); return its token."""
    db.query(EmailLink).filter(
        EmailLink.user_id == user.id,
        EmailLink.purpose == purpose,
        EmailLink.used_at.is_(None),
    ).delete()
    token = secrets.token_urlsafe(32)
    db.add(EmailLink(
        user_id=user.id,
        purpose=purpose,
        token_hash=_hash(token),
        new_email=new_email,
        expires_at=now() + lifetime,
    ))
    db.commit()
    return token


def use(db: Session, token: str, purpose: EmailLinkPurpose) -> EmailLink:
    """Mark the link used and return it, or raise `InvalidLink`. The caller commits."""
    link = db.query(EmailLink).filter(
        EmailLink.token_hash == _hash(token),
        EmailLink.purpose == purpose,
    ).first()
    if link is None:
        raise InvalidLink("This link is not valid. Ask for a new one.")
    if link.used_at is not None:
        raise InvalidLink("This link has already been used. Ask for a new one.")
    if link.expires_at <= now():
        raise InvalidLink("This link has expired. Ask for a new one.")
    link.used_at = now()
    return link


def pending_email(db: Session, user: User) -> str | None:
    """The new address of the User's email change still waiting for its link to be opened, or None.

    Stays pending after the link expires, so Resend can send a fresh one to it.
    """
    link = db.query(EmailLink).filter(
        EmailLink.user_id == user.id,
        EmailLink.purpose == EmailLinkPurpose.verify,
        EmailLink.used_at.is_(None),
    ).first()   # sending a verify link deletes the older unused ones, so there is at most one
    return link.new_email if link else None


def send_verify_link(db: Session, user: User, new_email: str | None = None) -> None:
    """Mail the User a new verify link. Raises `mail.MailError` if it can't be sent.

    With `new_email` (an email change) the link goes to that address and swaps it in when
    opened; otherwise it goes to the User's current address and verifies it.
    """
    token = _create(db, user, EmailLinkPurpose.verify, VERIFY_LINK_LIFETIME, new_email=new_email)
    link = f"{settings.app_base_url}/verify-email?token={token}"
    mail.send_email(
        to=new_email or user.email,
        subject="Confirm your email for Møgspar",
        body=(
            f"Hi {user.username},\n\n"
            "Open this link to confirm that this is your email address:\n\n"
            f"{link}\n\n"
            f"The link works once and expires in {VERIFY_LINK_LIFETIME.total_seconds() / 3600:.0f} hours. "
            + ("If you didn't ask to use this address for Møgspar" if new_email else "If you didn't sign up for Møgspar")
            + ", you can ignore this email.\n"
        ),
    )


def send_reset_link(db: Session, user: User) -> None:
    """Mail the User a new reset link. Raises `mail.MailError` if it can't be sent."""
    token = _create(db, user, EmailLinkPurpose.reset, RESET_LINK_LIFETIME)
    link = f"{settings.app_base_url}/reset-password?token={token}"
    mail.send_email(
        to=user.email,
        subject="Reset your Møgspar password",
        body=(
            f"Hi {user.username},\n\n"
            "Open this link to choose a new password:\n\n"
            f"{link}\n\n"
            f"The link works once and expires in {RESET_LINK_LIFETIME.total_seconds() / 3600:.0f} hour. "
            "If you didn't ask to reset your password, you can ignore this email.\n"
        ),
    )
