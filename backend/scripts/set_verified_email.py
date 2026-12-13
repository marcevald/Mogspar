"""
Set a User's email and mark it a Verified email, for a User who can't receive mail
at their address (so can't open a verify link). The email is stored in lowercase,
as register stores it.

On the VPS, in the running backend container:
    docker compose -f docker-compose.prod.yml exec backend python -m scripts.set_verified_email USERNAME EMAIL

Refuses, changing nothing, an unknown username, something that isn't an email, and
an email another User already has.
"""

import sys

from pydantic import TypeAdapter, ValidationError

import clock
from database import SessionLocal
from email_links import other_user_with_email
from models import User
from schemas import LowercaseEmail


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("Usage: python -m scripts.set_verified_email USERNAME EMAIL", file=sys.stderr)
        return 2
    username = args[0]
    try:
        email = TypeAdapter(LowercaseEmail).validate_python(args[1])
    except ValidationError:
        print(f"Refused: {args[1]} is not an email. Nothing changed.", file=sys.stderr)
        return 1

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        if user is None:
            print(f"Refused: there is no User with the username {username}. Nothing changed.", file=sys.stderr)
            return 1
        other = other_user_with_email(db, email, user)
        if other is not None:
            print(f"Refused: {email} is already the email of the User {other.username}. Nothing changed.", file=sys.stderr)
            return 1
        user.email = email
        user.email_verified_at = clock.now()
        db.commit()
        print(f"{username}: email set to {email} and marked verified.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
