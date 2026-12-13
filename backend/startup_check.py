"""
The start-up check: before the app touches the database, make sure the live Users
follow the rules login relies on. It only reads; it never fixes anything.
"""

import logging

from sqlalchemy import Engine, inspect, text

logger = logging.getLogger(__name__)


class UserDataCheckFailed(RuntimeError):
    """The live data breaks a rule; the app must not start until it is fixed by hand."""


def check_user_data(engine: Engine) -> None:
    """Raise UserDataCheckFailed, after logging each broken rule, if any User breaks one."""
    if not inspect(engine).has_table("users"):
        return  # a fresh database: create_all makes the table next

    with engine.connect() as conn:
        rows = conn.execute(text("SELECT username, email FROM users")).all()

    failures = []
    bad_emails = [username for username, email in rows if email != email.lower()]
    if bad_emails:
        failures.append(f"emails must be lowercase; Users with an email that isn't: {', '.join(bad_emails)}")
    bad_usernames = [username for username, _ in rows if "@" in username]
    if bad_usernames:
        failures.append(f'usernames must not contain "@"; Users whose username does: {", ".join(bad_usernames)}')

    if failures:
        for failure in failures:
            logger.error("Start-up check failed: %s", failure)
        raise UserDataCheckFailed("; ".join(failures))
