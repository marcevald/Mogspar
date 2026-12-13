"""
Copy the SQLite database to a backups folder, consistently, while the app runs,
and delete our own backups older than BACKUP_KEEP_DAYS (default 30).

Uses SQLite's online backup API, so the copy includes writes still in the -wal
file and is never half-written. The copy is checked with PRAGMA integrity_check
and only then renamed into place as mogspar-<UTC time>.db.

Standalone: imports nothing from the app, so it needs none of the app's settings.
The backup service in docker-compose.prod.yml runs it every night:
    python scripts/backup_db.py /app/data/mogspar.db /backups
"""

import os
import sqlite3
import sys
import time
from datetime import datetime, timezone

PREFIX = "mogspar-"


def backup(db_path: str, dest_dir: str) -> str:
    """Write a consistent copy of db_path into dest_dir; return the copy's path."""
    if not os.path.isfile(db_path):
        # sqlite3.connect would quietly create an empty database
        raise FileNotFoundError(db_path)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%MZ")
    target = os.path.join(dest_dir, f"{PREFIX}{stamp}.db")
    partial = target + ".partial"

    src = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    dst = sqlite3.connect(partial)
    try:
        src.backup(dst)
        result = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"integrity check failed: {result}")
    except BaseException:
        dst.close()
        os.remove(partial)
        raise
    finally:
        src.close()
    dst.close()

    os.replace(partial, target)
    return target


def prune(dest_dir: str, keep_days: int) -> list[str]:
    """Delete our backups (mogspar-*.db) older than keep_days; return what was deleted."""
    cutoff = time.time() - keep_days * 86400
    removed = []
    for name in sorted(os.listdir(dest_dir)):
        path = os.path.join(dest_dir, name)
        if name.startswith(PREFIX) and name.endswith(".db") and os.path.getmtime(path) < cutoff:
            os.remove(path)
            removed.append(path)
    return removed


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python scripts/backup_db.py DATABASE BACKUPS_FOLDER", file=sys.stderr)
        return 2
    db_path, dest_dir = sys.argv[1], sys.argv[2]
    keep_days = int(os.environ.get("BACKUP_KEEP_DAYS", "30"))

    target = backup(db_path, dest_dir)
    print(f"backup: wrote {target} ({os.path.getsize(target)} bytes)", flush=True)
    for path in prune(dest_dir, keep_days):
        print(f"backup: removed {path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
