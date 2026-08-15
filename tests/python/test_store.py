"""store/db.py: migrations, event ingestion, stats math, FSRS storage."""
import json
import sqlite3
from datetime import datetime

import pytest

from store import db


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    yield c
    c.close()


# ---------------------------------------------------------------- migrate

def test_migrate_is_idempotent(tmp_path):
    path = tmp_path / "t.db"
    db.connect(path).close()
    c = db.connect(path)  # second open must be a no-op, not a re-create
    assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    c.close()


def test_migrate_refuses_newer_schema(tmp_path):
    path = tmp_path / "t.db"
    db.connect(path).close()
    raw = sqlite3.connect(path)
    raw.execute(f"PRAGMA user_version = {db.SCHEMA_VERSION + 1}")
    raw.close()
    with pytest.raises(RuntimeError):
        db.connect(path)


# ---------------------------------------------------------------- events

def test_apply_events_stores_all_known_types(conn):
    events = [
        {"type": "snapshot", "course": "a", "state": {"xp": 10}, "at": 1000},
        {"type": "time", "course": "a", "module": "m00", "seconds": 30, "at": 2000},
        {"type": "xp", "course": "a", "amount": 5, "reason": "quiz", "at": 3000},
    ]
    assert db.apply_events(conn, events) == 3
    assert db.get_state(conn, "a") == {"xp": 10}
    t = conn.execute("SELECT module, seconds, at FROM time_events").fetchone()
    assert (t["module"], t["seconds"], t["at"]) == ("m00", 30, 2000)
    x = conn.execute("SELECT amount, reason FROM xp_events").fetchone()
    assert (x["amount"], x["reason"]) == (5, "quiz")


def test_apply_events_tolerates_unknown_types(conn):
    # An older server must not reject a newer engine's batch — the engine
    # would retry the outbox forever. Unknown types: counted, ignored.
    stored = db.apply_events(conn, [
        {"type": "hologram", "course": "a", "at": 1},
        {"type": "xp", "course": "a", "amount": 5, "at": 2},
    ])
    assert stored == 2
    assert conn.execute("SELECT COUNT(*) FROM xp_events").fetchone()[0] == 1


def test_apply_events_skips_courseless_and_zero_seconds(conn):
    stored = db.apply_events(conn, [
        {"type": "time", "seconds": 99, "at": 1},                     # no course
        {"type": "time", "course": "a", "seconds": 0, "at": 2},       # nothing to add
    ])
    assert stored == 1  # the zero-second one is counted (valid event, no row)
    assert conn.execute("SELECT COUNT(*) FROM time_events").fetchone()[0] == 0


def test_upsert_state_newer_wins_stale_loses(conn):
    db.upsert_state(conn, "a", {"xp": 1}, 1000)
    db.upsert_state(conn, "a", {"xp": 2}, 2000)
    assert db.get_state(conn, "a") == {"xp": 2}
    db.upsert_state(conn, "a", {"xp": 0}, 1500)  # stale snapshot arrives late
    assert db.get_state(conn, "a") == {"xp": 2}


def test_get_state_unknown_course_is_none(conn):
    assert db.get_state(conn, "yok") is None


# ---------------------------------------------------------------- stats

def _ms(*args):
    return int(datetime(*args).timestamp() * 1000)


def test_stats_today_vs_total(conn):
    now = datetime(2026, 8, 15, 20, 0)
    db.apply_events(conn, [
        {"type": "time", "course": "a", "seconds": 60, "at": _ms(2026, 8, 15, 10)},
        {"type": "time", "course": "a", "seconds": 100, "at": _ms(2026, 8, 14, 10)},
        {"type": "xp", "course": "a", "amount": 10, "at": _ms(2026, 8, 15, 10)},
        {"type": "xp", "course": "a", "amount": 40, "at": _ms(2026, 8, 14, 10)},
        {"type": "time", "course": "b", "seconds": 5, "at": _ms(2026, 8, 15, 11)},
    ])
    rows = db.stats(conn, now=now)
    assert [r["course"] for r in rows] == ["a", "b"]
    a = rows[0]
    assert (a["todaySeconds"], a["totalSeconds"]) == (60, 160)
    assert (a["todayXp"], a["totalXp"]) == (10, 50)
    assert a["lastActive"] == _ms(2026, 8, 15, 10)
    only_b = db.stats(conn, course="b", now=now)
    assert len(only_b) == 1 and only_b[0]["totalSeconds"] == 5


def test_stats_since_filter(conn):
    now = datetime(2026, 8, 15, 20, 0)
    db.apply_events(conn, [
        {"type": "time", "course": "a", "seconds": 60, "at": _ms(2026, 8, 15, 10)},
        {"type": "time", "course": "a", "seconds": 100, "at": _ms(2026, 8, 1, 10)},
    ])
    rows = db.stats(conn, since_ms=_ms(2026, 8, 10), now=now)
    assert rows[0]["totalSeconds"] == 60


def test_day_seconds_zero_fills_missing_days(conn):
    now = datetime(2026, 8, 15, 20, 0)
    db.apply_events(conn, [
        {"type": "time", "course": "a", "seconds": 42, "at": _ms(2026, 8, 13, 12)},
    ])
    days = db.day_seconds(conn, "a", 3, now=now)
    assert days == [("2026-08-13", 42), ("2026-08-14", 0), ("2026-08-15", 0)]


# ---------------------------------------------------------------- FSRS

def test_fsrs_due_and_known_ids_split(conn):
    db.fsrs_upsert_card(conn, "a:m00:7", "a", {"due": "2026-01-01T00:00:00.000Z"}, 1)
    db.fsrs_upsert_card(conn, "a:m00:8", "a", {"due": "2027-01-01T00:00:00.000Z"}, 1)
    out = db.fsrs_due(conn, "2026-06-01T00:00:00.000Z")
    assert [c["id"] for c in out["due"]] == ["a:m00:7"]
    assert sorted(out["knownIds"]) == ["a:m00:7", "a:m00:8"]


def test_fsrs_review_upserts_card_and_appends_audit_row(conn):
    payload = {"id": "a:m00:7", "course": "a", "rating": 3,
               "card": {"due": "2026-09-01T00:00:00.000Z", "stability": 2.5},
               "log": {"rating": 3}}
    db.fsrs_review(conn, payload, at=1000)
    card = conn.execute("SELECT * FROM fsrs_cards WHERE id='a:m00:7'").fetchone()
    assert json.loads(card["card_json"])["stability"] == 2.5
    # a second review updates the card in place, adds a second audit row
    payload["card"]["due"] = "2026-10-01T00:00:00.000Z"
    db.fsrs_review(conn, payload, at=2000)
    assert conn.execute("SELECT COUNT(*) FROM fsrs_cards").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM fsrs_reviews").fetchone()[0] == 2
    assert conn.execute("SELECT due FROM fsrs_cards").fetchone()[0].startswith("2026-10")


def test_fsrs_review_without_due_raises(conn):
    with pytest.raises(ValueError):
        db.fsrs_review(conn, {"id": "x", "course": "a", "rating": 1, "card": {}})
