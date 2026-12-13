"""
Make a User an admin (they can open the admin page), or with --remove take it away.

On the VPS, in the running backend container:
    docker compose -f docker-compose.prod.yml exec backend python -m scripts.set_admin USERNAME
    docker compose -f docker-compose.prod.yml exec backend python -m scripts.set_admin USERNAME --remove

Refuses, changing nothing, an unknown username.
"""

import sys

from database import SessionLocal
from models import User


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    remove = "--remove" in args
    names = [a for a in args if a != "--remove"]
    if len(names) != 1:
        print("Usage: python -m scripts.set_admin USERNAME [--remove]", file=sys.stderr)
        return 2
    username = names[0]

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        if user is None:
            print(f"Refused: there is no User with the username {username}. Nothing changed.", file=sys.stderr)
            return 1
        user.is_admin = not remove
        db.commit()
        print(f"{username} is {'no longer' if remove else 'now'} an admin.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
