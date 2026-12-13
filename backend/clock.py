"""The app's one clock: every "now" the app stores or compares goes through `now()`.

Call it as `clock.now()` (not `from clock import now`), so the tests' fake clock can move it.
"""

from datetime import datetime, timezone


def now() -> datetime:
    """The current time in UTC, naive like the other datetimes in the database."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
