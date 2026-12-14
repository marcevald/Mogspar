"""One-time email links: the verify link that proves a Verified email, and the reset link.

A link carries a long random token; only its SHA-256 hash is stored. A link works while it is
unused, unexpired and not superseded: once a new link of a purpose has gone out, the User's
older unused links of that purpose stop working. Old links are kept (marked superseded or
used), since the ones the User asked for are what `REQUESTED_SEND_LIMITS` counts.
"""

import hashlib
import logging
import secrets
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy.orm import Session

import clock
import mail
from config import settings
from models import EmailLink, EmailLinkPurpose, User

logger = logging.getLogger("mogspar.mail")

VERIFY_LINK_LIFETIME = timedelta(hours=48)
RESET_LINK_LIFETIME = timedelta(hours=1)


class InvalidLink(Exception):
    """The link is unknown, already used, superseded or expired. The message is fit to show the User."""


class TooManySends(Exception):
    """The User asked for links too often. The message is fit to show the User."""


# Links a User asks for (Resend, and a changed email) count together, per User.
REQUESTED_SEND_LIMITS = (
    (timedelta(minutes=1), 1, "An email was sent less than a minute ago. Please wait a minute and try again."),
    (timedelta(hours=1), 5, "You have asked for 5 emails in the last hour. Please wait a while and try again."),
)


def _check_requested_send_limits(db: Session, user: User) -> None:
    """Raise `TooManySends` if the User has asked for as many links as a limit allows.

    Counted from the stored links the User asked for, so the limits hold across the backend's
    workers and restarts. A link whose mail failed was deleted, so it doesn't count.
    """
    started = clock.now()
    for window, most, message in REQUESTED_SEND_LIMITS:
        sent = db.query(EmailLink).filter(
            EmailLink.user_id == user.id,
            EmailLink.requested.is_(True),
            EmailLink.created_at > started - window,
        ).count()
        if sent >= most:
            raise TooManySends(message)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _send_link(db: Session, user: User, purpose: EmailLinkPurpose, lifetime: timedelta, page: str,
               to: str, subject: str, body: Callable[[str], str],
               new_email: str | None = None, requested: bool = False) -> None:
    """Store a new link, mail `body(url)` to `to`, then supersede the User's older unused links
    of this purpose. Raises `mail.MailError` if the mail can't be sent, after deleting the new
    link, so a failed send changes nothing; with `requested`, raises `TooManySends` first if
    the User is over `REQUESTED_SEND_LIMITS`.
    """
    if requested:
        _check_requested_send_limits(db, user)
    token = secrets.token_urlsafe(32)
    sent_at = clock.now()
    link = EmailLink(
        user_id=user.id,
        purpose=purpose,
        token_hash=_hash(token),
        new_email=new_email,
        requested=requested,
        expires_at=sent_at + lifetime,
        created_at=sent_at,
    )
    db.add(link)
    db.commit()   # stored before sending, so another worker's limit check sees it

    try:
        mail.send_email(to=to, subject=subject, body=body(f"{settings.app_base_url}/{page}?token={token}"))
    except mail.MailError:
        db.delete(link)
        db.commit()
        raise
    logger.info("Sent a %s link to User %s", purpose.value, user.username)

    db.query(EmailLink).filter(
        EmailLink.user_id == user.id,
        EmailLink.purpose == purpose,
        EmailLink.id != link.id,
        EmailLink.used_at.is_(None),
        EmailLink.superseded_at.is_(None),
    ).update({EmailLink.superseded_at: sent_at})
    db.commit()


def redeem(db: Session, token: str, purpose: EmailLinkPurpose) -> EmailLink:
    """Mark the link used and return it, or raise `InvalidLink`. The caller commits."""
    link = db.query(EmailLink).filter(
        EmailLink.token_hash == _hash(token),
        EmailLink.purpose == purpose,
    ).first()
    if link is None:
        raise InvalidLink("This link is not valid. Ask for a new one.")
    if link.used_at is not None:
        raise InvalidLink("This link has already been used. Ask for a new one.")
    if link.superseded_at is not None:
        raise InvalidLink("A newer link has been sent since this one. Use the newest link, or ask for a new one.")
    if link.expires_at <= clock.now():
        raise InvalidLink("This link has expired. Ask for a new one.")
    link.used_at = clock.now()
    return link


def verify_link_out(db: Session, user: User) -> bool:
    """Whether the User has a verify link that still works: unused, not superseded, unexpired.

    False for a User from before verification existed, or whose mail failed, so the "check
    your email" screen doesn't claim a mail was sent.
    """
    return db.query(EmailLink.id).filter(
        EmailLink.user_id == user.id,
        EmailLink.purpose == EmailLinkPurpose.verify,
        EmailLink.used_at.is_(None),
        EmailLink.superseded_at.is_(None),
        EmailLink.expires_at > clock.now(),
    ).first() is not None


def pending_email(db: Session, user: User) -> str | None:
    """The new address of the User's email change still waiting for its link to be opened, or None.

    Stays pending after the link expires, so Resend can send a fresh one to it.
    """
    link = db.query(EmailLink).filter(
        EmailLink.user_id == user.id,
        EmailLink.purpose == EmailLinkPurpose.verify,
        EmailLink.used_at.is_(None),
        EmailLink.superseded_at.is_(None),
    ).order_by(EmailLink.id.desc()).first()
    return link.new_email if link else None


def other_user_with_email(db: Session, email: str, user: User | None = None) -> User | None:
    """The User, other than `user`, whose email is this (lowercase) address, or None."""
    query = db.query(User).filter(User.email == email)
    if user is not None:
        query = query.filter(User.id != user.id)
    return query.first()


def send_verify_link(db: Session, user: User, new_email: str | None = None, requested: bool = False) -> None:
    """Mail the User a new verify link. Raises `mail.MailError` if it can't be sent.

    With `new_email` (an email change) the link goes to that address and swaps it in when
    opened; otherwise it goes to the User's current address and verifies it. `requested`: the
    logged-in User asked for it (Resend, change email), so it is held to `REQUESTED_SEND_LIMITS`
    (raises `TooManySends`).
    """
    hours = VERIFY_LINK_LIFETIME.total_seconds() / 3600
    ignore_if = "If you didn't ask to use this address for Møgspar" if new_email else "If you didn't sign up for Møgspar"
    _send_link(
        db, user, EmailLinkPurpose.verify, VERIFY_LINK_LIFETIME, "verify-email",
        to=new_email or user.email,
        new_email=new_email,
        requested=requested,
        subject="Verify your email for Møgspar",
        body=lambda url: (
            f"Hi {user.username},\n\n"
            "Open this link to verify that this is your email address:\n\n"
            f"{url}\n\n"
            f"The link works once and expires in {hours:.0f} hours. "
            f"{ignore_if}, you can ignore this email.\n"
        ),
    )


def send_reset_link(db: Session, user: User) -> None:
    """Mail the User a new reset link. Raises `mail.MailError` if it can't be sent."""
    hours = RESET_LINK_LIFETIME.total_seconds() / 3600
    _send_link(
        db, user, EmailLinkPurpose.reset, RESET_LINK_LIFETIME, "reset-password",
        to=user.email,
        subject="Reset your Møgspar password",
        body=lambda url: (
            f"Hi {user.username},\n\n"
            "Open this link to choose a new password:\n\n"
            f"{url}\n\n"
            f"The link works once and expires in {hours:.0f} hour. "
            "If you didn't ask to reset your password, you can ignore this email.\n"
        ),
    )
