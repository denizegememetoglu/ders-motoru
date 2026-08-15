"""P5 gate: `ders review` runs the SAME vendored ts-fsrs bundle as the
browser (via cli/fsrs_runner.mjs) and mirrors views/review.js queue rules."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil

import pytest

from cli.review import FsrsRunner, build_queue, collect_cards, run_review, strip_html
from store import db

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"

needs_node = pytest.mark.skipif(
    shutil.which("node") is None
    or not (ROOT / "engine" / "vendor" / "fsrs" / "fsrs.js").is_file(),
    reason="node veya vendored fsrs paketi yok")


# ---------------------------------------------------------------- pure logic

def test_collect_cards_uses_the_engines_stable_ids():
    pool = collect_cards(FIXTURES)
    ids = {c["id"] for c in pool}
    assert "course_ok:m00:11" in ids and "course_ok:m01:7" in ids
    card = next(c for c in pool if c["id"] == "course_ok:m00:11")
    assert card["courseTitle"] == "Test Adası"
    assert strip_html(card["front"]) == "threshold ne demek?"  # tags gone
    # course_broken has no content/manifest.json — silently skipped
    assert all(c["course"] == "course_ok" for c in pool)


def test_build_queue_mirrors_the_browser_rules():
    now_iso = "2026-08-15T12:00:00+00:00"
    pool = [{"id": "k:a"}, {"id": "k:b"}, {"id": "k:c"}]
    due_result = {
        "due": [{"id": "k:a", "card": {"due": "2026-08-14T09:00:00.000Z"}}],
        "knownIds": ["k:a", "k:b"],
    }
    queue = build_queue(pool, due_result, now_iso)
    # a: due with stored state; b: known + not due → out; c: new → due now
    assert [(c["id"], c["state"] is None) for c in queue] == [("k:a", False), ("k:c", True)]


# ---------------------------------------------------------------- the bridge

@needs_node
def test_runner_schedules_like_ts_fsrs():
    now = datetime.now(timezone.utc)
    with FsrsRunner(ROOT) as runner:
        preview = runner.request({"op": "preview", "card": None, "now": now.isoformat()})
        dues = {r: datetime.fromisoformat(preview["due"][str(r)]) for r in (1, 2, 3, 4)}
        assert dues[1] < dues[4]  # "tekrar" comes back before "kolay"
        result = runner.request({"op": "schedule", "card": None, "rating": 3,
                                 "now": now.isoformat()})
        card = result["card"]
        assert datetime.fromisoformat(card["due"]) > now
        assert card["reps"] == 1 and result["log"]["rating"] == 3
        # a second review of the SAME card pushes the schedule further out
        again = runner.request({"op": "schedule", "card": card, "rating": 3,
                                "now": (now + timedelta(days=1)).isoformat()})
        assert again["card"]["reps"] == 2


# ---------------------------------------------------------------- end to end

@needs_node
def test_review_session_stores_cards_and_they_leave_the_queue(tmp_path):
    db_path = tmp_path / "ders.db"
    transcript: list[str] = []
    answers = iter(["", "3"])  # Enter: show back, then rate "good"

    rc = run_review(ROOT, FIXTURES, db_path, limit=1,
                    out=transcript.append, ask=lambda prompt: next(answers))
    assert rc == 0
    assert any("1 kart tekrar edildi" in line for line in transcript)

    conn = db.connect(db_path)
    try:
        state = db.fsrs_due(conn, datetime.now(timezone.utc).isoformat())
        assert state["due"] == []            # rated "good" → not due today
        assert len(state["knownIds"]) == 1   # exactly the reviewed card
        (n_reviews,) = conn.execute("SELECT COUNT(*) FROM fsrs_reviews").fetchone()
        assert n_reviews == 1
    finally:
        conn.close()

    # Same db again: the reviewed card must stay out, the other one comes up.
    transcript.clear()
    answers = iter(["q"])
    rc = run_review(ROOT, FIXTURES, db_path, out=transcript.append,
                    ask=lambda prompt: next(answers))
    assert rc == 0
    assert any("1 kart vadesi gelmiş" in line for line in transcript)


def test_review_without_cards_or_vendor_degrades_politely(tmp_path):
    transcript: list[str] = []
    rc = run_review(ROOT, tmp_path / "bos-kurslar", tmp_path / "ders.db",
                    out=transcript.append, ask=lambda prompt: "")
    if (ROOT / "engine" / "vendor" / "fsrs" / "fsrs.js").is_file() and shutil.which("node"):
        assert rc == 0 and any("flashcard yok" in line for line in transcript)
    else:
        assert rc == 1 and any("HATA" in line for line in transcript)
