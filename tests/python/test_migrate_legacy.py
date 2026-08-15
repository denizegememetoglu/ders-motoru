"""store/migrate_legacy.py: both dump shapes, idempotency, no invented numbers."""
import json

import pytest

from store import db, migrate_legacy


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    yield c
    c.close()


def test_bare_prototype_blob_lands_under_default_slug(conn):
    dump = {"ders-engine-v1": json.dumps({"xp": 420, "passed": {"m00": True}})}
    summary = migrate_legacy.import_dump(conn, dump, default_slug="tez")
    assert summary == {"states": 1, "days": 0, "cards": 0}
    assert db.get_state(conn, "tez")["xp"] == 420


def test_multi_course_dump(conn):
    dump = {
        "ders-engine-v1:mat": json.dumps({"xp": 10, "passed": {}}),
        "ders-engine-v1:time:mat:2026-08-10": "600",
        "ders-engine-v1:time:mat:2026-08-11": "300",
        "ders-engine-v1:time-total:mat": "999999",  # derived — must be ignored
        "ders-engine-v1:fsrs": json.dumps(
            {"mat:m00:3": {"due": "2026-08-20T00:00:00.000Z"}}),
        "ders-engine-v1:outbox": "[]",  # reserved key, not a course blob
        "unrelated-app-key": "hi",
    }
    summary = migrate_legacy.import_dump(conn, dump)
    assert summary == {"states": 1, "days": 2, "cards": 1}
    total = conn.execute(
        "SELECT SUM(seconds) FROM time_events WHERE course='mat'").fetchone()[0]
    assert total == 900  # the 999999 time-total never entered
    assert db.get_state(conn, "mat")["xp"] == 10
    # imported cards get NO fake review rows — reviews are real events only
    assert conn.execute("SELECT COUNT(*) FROM fsrs_reviews").fetchone()[0] == 0


def test_reimport_is_idempotent(conn):
    dump = {
        "ders-engine-v1:mat": json.dumps({"xp": 10, "passed": {}}),
        "ders-engine-v1:time:mat:2026-08-10": "600",
        "ders-engine-v1:fsrs": json.dumps(
            {"mat:m00:3": {"due": "2026-08-20T00:00:00.000Z"}}),
    }
    migrate_legacy.import_dump(conn, dump)
    migrate_legacy.import_dump(conn, dump)  # imported day rows replaced, not doubled
    total = conn.execute(
        "SELECT SUM(seconds) FROM time_events WHERE course='mat'").fetchone()[0]
    assert total == 600
    assert conn.execute("SELECT COUNT(*) FROM fsrs_cards").fetchone()[0] == 1
