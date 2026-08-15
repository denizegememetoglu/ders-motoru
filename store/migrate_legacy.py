"""Import a browser localStorage dump into the SQLite store.

Input: the JSON object you get from DevTools with
    copy(JSON.stringify(localStorage))
saved to a file. Two shapes are understood:

  - this engine's own keys:  ders-engine-v1:<slug>          state blob
                             ders-engine-v1:time:<slug>:<Y-M-D>  day seconds
                             ders-engine-v1:time-total:<slug>    (derived, ignored)
                             ders-engine-v1:fsrs                 {id: Card}
  - the single-course legacy prototype: one bare "ders-engine-v1" blob,
    imported under --slug.

Idempotent: state upserts by timestamp, imported time rows are tagged
module='__import__' and replaced wholesale on re-import, FSRS cards upsert
by id. Standard library only.
"""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime

from . import db

PREFIX = "ders-engine-v1"
IMPORT_TAG = "__import__"

# keys under the prefix that are not course state blobs
_RESERVED = {"outbox", "fsrs"}


def _maybe_json(value):
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def import_dump(conn: sqlite3.Connection, dump: dict, default_slug: str = "legacy") -> dict:
    """Returns a summary dict: what was imported."""
    now_ms = int(time.time() * 1000)
    summary = {"states": 0, "days": 0, "cards": 0}
    time_rows: list[tuple[str, str, int]] = []  # (slug, Y-M-D, seconds)

    for key, raw in dump.items():
        if key == PREFIX:  # single-course legacy prototype
            blob = _maybe_json(raw)
            if isinstance(blob, dict):
                db.upsert_state(conn, default_slug, blob, now_ms)
                summary["states"] += 1
            continue
        if not key.startswith(PREFIX + ":"):
            continue
        rest = key[len(PREFIX) + 1:]

        if rest == "fsrs":
            cards = _maybe_json(raw)
            if isinstance(cards, dict):
                with conn:
                    for card_id, card in cards.items():
                        if isinstance(card, dict) and card.get("due"):
                            db.fsrs_upsert_card(conn, card_id, card_id.split(":")[0],
                                                card, now_ms)
                            summary["cards"] += 1
            continue
        if rest.startswith("time-total:"):
            continue  # derivable from the day rows; never invent numbers
        if rest.startswith("time:"):
            try:
                _, slug, day = rest.split(":", 2)
                seconds = int(raw)
            except ValueError:
                continue
            if seconds > 0:
                time_rows.append((slug, day, seconds))
            continue
        if rest in _RESERVED:
            continue

        blob = _maybe_json(raw)  # ders-engine-v1:<slug> state blob
        if isinstance(blob, dict) and ("xp" in blob or "passed" in blob):
            db.upsert_state(conn, rest, blob, now_ms)
            summary["states"] += 1

    with conn:
        for slug in {slug for slug, _, _ in time_rows}:
            conn.execute("DELETE FROM time_events WHERE course = ? AND module = ?",
                         (slug, IMPORT_TAG))
        for slug, day, seconds in time_rows:
            noon = datetime.strptime(day, "%Y-%m-%d").replace(hour=12)
            conn.execute(
                "INSERT INTO time_events (course, module, seconds, at) VALUES (?,?,?,?)",
                (slug, IMPORT_TAG, seconds, int(noon.timestamp() * 1000)))
            summary["days"] += 1
    return summary
