"""
Tests for scripts/backup_db.py — the nightly SQLite backup.
"""

import os
import sqlite3
import time

import pytest

from scripts.backup_db import backup, prune


@pytest.fixture(autouse=True)
def clean_db():
    """These tests use their own databases, not the app's: nothing to wipe."""
    yield


@pytest.fixture
def source_db(tmp_path):
    path = tmp_path / "mogspar.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, code TEXT)")
    conn.execute("INSERT INTO games (code) VALUES ('MØG-47')")
    conn.commit()
    conn.close()
    return path


def test_backup_copies_the_data(source_db, tmp_path):
    dest = tmp_path / "backups"
    dest.mkdir()

    target = backup(str(source_db), str(dest))

    assert os.path.basename(target).startswith("mogspar-")
    assert target.endswith(".db")
    conn = sqlite3.connect(target)
    assert conn.execute("SELECT code FROM games").fetchall() == [("MØG-47",)]
    conn.close()


def test_backup_includes_uncheckpointed_wal_writes(source_db, tmp_path):
    dest = tmp_path / "backups"
    dest.mkdir()
    writer = sqlite3.connect(source_db)
    writer.execute("PRAGMA journal_mode=WAL")
    writer.execute("INSERT INTO games (code) VALUES ('MØG-48')")
    writer.commit()  # stays open: the row is only in the -wal file

    target = backup(str(source_db), str(dest))
    writer.close()

    conn = sqlite3.connect(target)
    assert conn.execute("SELECT count(*) FROM games").fetchone() == (2,)
    conn.close()


def test_backup_leaves_no_temporary_file(source_db, tmp_path):
    dest = tmp_path / "backups"
    dest.mkdir()

    backup(str(source_db), str(dest))

    assert [f for f in os.listdir(dest) if not f.endswith(".db")] == []


def test_backup_refuses_a_missing_database(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup(str(tmp_path / "nope.db"), str(tmp_path))
    assert not (tmp_path / "nope.db").exists()


def test_prune_removes_only_old_backups(tmp_path):
    old = tmp_path / "mogspar-2026-01-01T0300Z.db"
    new = tmp_path / "mogspar-2026-12-13T0300Z.db"
    other = tmp_path / "moved-by-hand.db"
    for f in (old, new, other):
        f.write_bytes(b"x")
    forty_days_ago = time.time() - 40 * 86400
    os.utime(old, (forty_days_ago, forty_days_ago))
    os.utime(other, (forty_days_ago, forty_days_ago))

    removed = prune(str(tmp_path), keep_days=30)

    assert removed == [str(old)]
    assert not old.exists()
    assert new.exists()
    assert other.exists()  # not one of ours: left alone
