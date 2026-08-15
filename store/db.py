"""SQLite store for study progress.

Design rule: the engine owns ALL gameplay arithmetic (XP, streaks, module
passes). The server stores what the engine reports — state snapshots
verbatim, append-only time and XP events for stats, FSRS cards exactly as
the browser-side scheduler produced them — and never recomputes any of it.

Standard library only: this module runs at study time.
"""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE courses (
    slug        TEXT PRIMARY KEY,
    state_json  TEXT NOT NULL DEFAULT '{}',
    updated_at  INTEGER NOT NULL            -- ms epoch
);
CREATE TABLE time_events (
    id          INTEGER PRIMARY KEY,
    course      TEXT NOT NULL,
    module      TEXT,
    seconds     INTEGER NOT NULL,
    at          INTEGER NOT NULL            -- ms epoch, client-stamped
);
CREATE INDEX idx_time_course_at ON time_events(course, at);
CREATE TABLE xp_events (
    id          INTEGER PRIMARY KEY,
    course      TEXT NOT NULL,
    amount      INTEGER NOT NULL,
    reason      TEXT NOT NULL DEFAULT '',
    at          INTEGER NOT NULL
);
CREATE INDEX idx_xp_course_at ON xp_events(course, at);
CREATE TABLE fsrs_cards (
    id          TEXT PRIMARY KEY,           -- <course>:<module>:<blockIndex>
    course      TEXT NOT NULL,
    card_json   TEXT NOT NULL,              -- ts-fsrs Card, verbatim
    due         TEXT NOT NULL,              -- ISO timestamp, for the due query
    updated_at  INTEGER NOT NULL
);
CREATE INDEX idx_fsrs_course ON fsrs_cards(course);
CREATE TABLE fsrs_reviews (
    id          INTEGER PRIMARY KEY,
    card_id     TEXT NOT NULL,
    course      TEXT NOT NULL,
    rating      INTEGER NOT NULL,
    log_json    TEXT,
    at          INTEGER NOT NULL
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open (creating and migrating if needed) the store database."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        with conn:
            conn.executescript(_SCHEMA)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    elif version > SCHEMA_VERSION:
        raise RuntimeError(
            f"veritabanı şeması v{version}, bu kod v{SCHEMA_VERSION} bekliyor — kodu güncelle")
    # future migrations: elif version == 1: ... bump stepwise


# ---------------------------------------------------------------- events

def apply_events(conn: sqlite3.Connection, events: list[dict]) -> int:
    """Apply one engine outbox batch in a single transaction.

    Unknown event types are counted but ignored: an older server must not
    reject a newer engine's batch (the engine would retry it forever).
    """
    stored = 0
    with conn:
        for event in events:
            etype = event.get("type")
            course = str(event.get("course") or "")
            at = int(event.get("at") or time.time() * 1000)
            if not course:
                continue
            if etype == "snapshot":
                upsert_state(conn, course, event.get("state") or {}, at)
            elif etype == "time":
                seconds = int(event.get("seconds") or 0)
                if seconds > 0:
                    conn.execute(
                        "INSERT INTO time_events (course, module, seconds, at) VALUES (?,?,?,?)",
                        (course, event.get("module"), seconds, at))
            elif etype == "xp":
                conn.execute(
                    "INSERT INTO xp_events (course, amount, reason, at) VALUES (?,?,?,?)",
                    (course, int(event.get("amount") or 0), str(event.get("reason") or ""), at))
            stored += 1
    return stored


def upsert_state(conn: sqlite3.Connection, slug: str, state: dict, at: int) -> None:
    conn.execute(
        """INSERT INTO courses (slug, state_json, updated_at) VALUES (?,?,?)
           ON CONFLICT(slug) DO UPDATE SET
             state_json = excluded.state_json,
             updated_at = excluded.updated_at
           WHERE excluded.updated_at >= courses.updated_at""",
        (slug, json.dumps(state, ensure_ascii=False), at))


def get_state(conn: sqlite3.Connection, slug: str) -> dict | None:
    row = conn.execute("SELECT state_json FROM courses WHERE slug = ?", (slug,)).fetchone()
    return json.loads(row["state_json"]) if row else None


# ---------------------------------------------------------------- stats

def _day_bounds_ms(now: datetime) -> tuple[int, int]:
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000), int((start + timedelta(days=1)).timestamp() * 1000)


def stats(conn: sqlite3.Connection, course: str | None = None,
          since_ms: int | None = None, now: datetime | None = None) -> list[dict]:
    """Per-course aggregates. Local-midnight day boundary, like the engine's
    localStorage day counters."""
    now = now or datetime.now()
    day_lo, day_hi = _day_bounds_ms(now)
    where, params = "", []
    if course:
        where += " AND course = ?"
        params.append(course)
    if since_ms is not None:
        where += " AND at >= ?"
        params.append(since_ms)

    out: dict[str, dict] = {}

    def row_for(slug: str) -> dict:
        return out.setdefault(slug, {
            "course": slug, "todaySeconds": 0, "totalSeconds": 0,
            "todayXp": 0, "totalXp": 0, "lastActive": None,
        })

    for r in conn.execute(
            f"""SELECT course,
                       SUM(seconds) AS total,
                       SUM(CASE WHEN at >= ? AND at < ? THEN seconds ELSE 0 END) AS today,
                       MAX(at) AS last
                FROM time_events WHERE 1=1 {where} GROUP BY course""",
            [day_lo, day_hi, *params]):
        row = row_for(r["course"])
        row["totalSeconds"] = r["total"] or 0
        row["todaySeconds"] = r["today"] or 0
        row["lastActive"] = r["last"]
    for r in conn.execute(
            f"""SELECT course,
                       SUM(amount) AS total,
                       SUM(CASE WHEN at >= ? AND at < ? THEN amount ELSE 0 END) AS today
                FROM xp_events WHERE 1=1 {where} GROUP BY course""",
            [day_lo, day_hi, *params]):
        row = row_for(r["course"])
        row["totalXp"] = r["total"] or 0
        row["todayXp"] = r["today"] or 0
    return sorted(out.values(), key=lambda r: r["course"])


def day_seconds(conn: sqlite3.Connection, course: str, days: int,
                now: datetime | None = None) -> list[tuple[str, int]]:
    """[(YYYY-MM-DD, seconds), ...] for the last `days` local days — for the
    CLI's bar chart. Days with no events are present with 0."""
    now = now or datetime.now()
    start_day = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    lo = int(start_day.timestamp() * 1000)
    buckets = {(start_day + timedelta(days=i)).strftime("%Y-%m-%d"): 0 for i in range(days)}
    for r in conn.execute(
            "SELECT at, seconds FROM time_events WHERE course = ? AND at >= ?", (course, lo)):
        key = datetime.fromtimestamp(r["at"] / 1000).strftime("%Y-%m-%d")
        if key in buckets:
            buckets[key] += r["seconds"]
    return sorted(buckets.items())


# ---------------------------------------------------------------- FSRS

def fsrs_due(conn: sqlite3.Connection, now_iso: str) -> dict:
    """The api/fsrs/due contract: cards due now, plus every id the server
    knows (so the engine can tell "known but not due" from "new")."""
    due = [
        {"id": r["id"], "course": r["course"], "card": json.loads(r["card_json"])}
        for r in conn.execute(
            "SELECT id, course, card_json FROM fsrs_cards WHERE due <= ? ORDER BY due", (now_iso,))
    ]
    known = [r["id"] for r in conn.execute("SELECT id FROM fsrs_cards")]
    return {"due": due, "knownIds": known}


def fsrs_upsert_card(conn: sqlite3.Connection, card_id: str, course: str,
                     card: dict, at: int) -> None:
    if not card_id or not card.get("due"):
        raise ValueError("fsrs kart: id ve card.due zorunlu")
    conn.execute(
        """INSERT INTO fsrs_cards (id, course, card_json, due, updated_at) VALUES (?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             card_json = excluded.card_json,
             due = excluded.due,
             updated_at = excluded.updated_at""",
        (card_id, course or card_id.split(":")[0],
         json.dumps(card, ensure_ascii=False), str(card["due"]), at))


def fsrs_review(conn: sqlite3.Connection, payload: dict, at: int | None = None) -> None:
    """Store one review: the scheduled card verbatim + an audit log row."""
    card = payload.get("card") or {}
    card_id = str(payload.get("id") or "")
    at = at if at is not None else int(time.time() * 1000)
    with conn:
        fsrs_upsert_card(conn, card_id, str(payload.get("course") or ""), card, at)
        conn.execute(
            "INSERT INTO fsrs_reviews (card_id, course, rating, log_json, at) VALUES (?,?,?,?,?)",
            (card_id, str(payload.get("course") or ""), int(payload.get("rating") or 0),
             json.dumps(payload.get("log"), ensure_ascii=False) if payload.get("log") else None, at))
