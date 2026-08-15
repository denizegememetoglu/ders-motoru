"""`ders review`: the global FSRS queue in the terminal.

Scheduling itself never happens in Python — cli/fsrs_runner.mjs loads the
same vendored ts-fsrs bundle the browser uses, so a card reviewed here and
a card reviewed in the engine follow identical schedules. This module only
builds the queue (same rules as views/review.js) and stores results.
Standard library only: review is a study-time command.
"""
from __future__ import annotations

from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import shutil
import subprocess

from store import db

_TAGS = re.compile(r"<[^>]+>")


def strip_html(text: str) -> str:
    return html.unescape(_TAGS.sub("", str(text))).strip()


def _now_iso() -> str:
    # Same convention as the server's api/fsrs/due: ISO-8601 UTC, so the
    # store's lexicographic due-date comparison stays consistent everywhere.
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- queue

def collect_cards(courses_dir: Path) -> list[dict]:
    """Every flashcard in every built course, with the engine's stable ids
    (`<slug>:<moduleId>:<blockIndex>` — views/review.js uses the same)."""
    out: list[dict] = []
    if not courses_dir.is_dir():
        return out
    for course_dir in sorted(courses_dir.iterdir()):
        manifest_path = course_dir / "content" / "manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        slug = course_dir.name
        title = str((manifest.get("course") or {}).get("title") or slug)
        for module_file in manifest.get("modules", []):
            try:
                module = json.loads(
                    (course_dir / "content" / module_file).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for i, block in enumerate(module.get("blocks", [])):
                if isinstance(block, dict) and block.get("type") == "flashcard":
                    out.append({
                        "id": f"{slug}:{module.get('id')}:{i}",
                        "course": slug,
                        "courseTitle": title,
                        "mod": str(module.get("id")),
                        "front": str(block.get("front", "")),
                        "back": str(block.get("back", "")),
                    })
    return out


def build_queue(pool: list[dict], due_result: dict, now_iso: str) -> list[dict]:
    """views/review.js rules: due cards carry their stored state, cards the
    store knows but that are not due stay out, unseen cards are new (due now)."""
    due_map = {d["id"]: d["card"] for d in due_result.get("due", [])}
    known = set(due_result.get("knownIds", []))
    queue = []
    for card in pool:
        state = due_map.get(card["id"])
        if state is None and card["id"] in known:
            continue
        queue.append({**card, "state": state})  # state None → brand new
    queue.sort(key=lambda c: (c["state"] or {}).get("due") or now_iso)
    return queue


# ---------------------------------------------------------------- node bridge

class FsrsRunner:
    """One long-lived node process speaking NDJSON; use as a context manager."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.proc: subprocess.Popen | None = None

    def check(self) -> str | None:
        if not (self.root / "engine" / "vendor" / "fsrs" / "fsrs.js").is_file():
            return "engine/vendor/fsrs/fsrs.js yok — önce scripts/fetch_vendor.sh"
        if shutil.which("node") is None:
            return "node bulunamadı — FSRS zamanlaması motordaki paketle çalışır"
        return None

    def __enter__(self) -> "FsrsRunner":
        self.proc = subprocess.Popen(
            ["node", str(self.root / "cli" / "fsrs_runner.mjs")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8")
        ready = json.loads(self.proc.stdout.readline() or "{}")
        if not ready.get("ready"):
            raise RuntimeError(f"fsrs runner başlamadı: {ready.get('error', '?')}")
        return self

    def request(self, job: dict) -> dict:
        assert self.proc is not None
        self.proc.stdin.write(json.dumps(job, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("fsrs runner beklenmedik şekilde kapandı")
        reply = json.loads(line)
        if "error" in reply:
            raise RuntimeError(f"fsrs runner: {reply['error']}")
        return reply

    def __exit__(self, *exc) -> None:
        if self.proc is not None:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
            self.proc = None


# ---------------------------------------------------------------- the loop

def _fmt_days(due_iso: str, now: datetime) -> str:
    days = round((datetime.fromisoformat(due_iso) - now).total_seconds() / 86_400)
    if days <= 0:
        return "bugün"
    if days == 1:
        return "yarın"
    return f"{days}g"


def run_review(root: Path, courses_dir: Path, db_path: Path, *,
               limit: int | None = None, out=print, ask=input) -> int:
    runner = FsrsRunner(root)
    error = runner.check()
    if error:
        out(f"HATA: {error}")
        return 1
    pool = collect_cards(courses_dir)
    if not pool:
        out("Hiç flashcard yok — önce bir kurs derle.")
        return 0

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    conn = db.connect(db_path)
    try:
        queue = build_queue(pool, db.fsrs_due(conn, now_iso), now_iso)
        if limit:
            queue = queue[:limit]
        if not queue:
            out("Vadesi gelen kart yok. 🎉")
            return 0
        out(f"{len(queue)} kart vadesi gelmiş. Puan: 1 tekrar · 2 zor · 3 iyi · 4 kolay · q çık")
        done = 0
        with runner:
            while queue:
                item = queue.pop(0)
                out("")
                out(f"■ {item['courseTitle']} · {item['mod']} · kalan {len(queue) + 1}")
                out(f"  {strip_html(item['front'])}")
                if ask("  [Enter: cevabı gör, q: çık] ").strip().lower() == "q":
                    break
                out(f"  → {strip_html(item['back'])}")
                preview = runner.request({"op": "preview", "card": item["state"], "now": now_iso})
                hints = "  ".join(f"{r}:{_fmt_days(preview['due'][str(r)], now)}"
                                  for r in (1, 2, 3, 4))
                answer = ask(f"  puan ({hints}) [3] ").strip().lower()
                if answer == "q":
                    break
                rating = int(answer) if answer in {"1", "2", "3", "4"} else 3
                result = runner.request({"op": "schedule", "card": item["state"],
                                         "rating": rating, "now": _now_iso()})
                db.fsrs_review(conn, {"id": item["id"], "course": item["course"],
                                      "rating": rating, "card": result["card"],
                                      "log": result.get("log")})
                if rating == 1:
                    queue.append({**item, "state": result["card"]})  # tekrar: aynı oturumda döner
                else:
                    done += 1
        out("")
        out(f"Bugünlük bu kadar — {done} kart tekrar edildi.")
    finally:
        conn.close()
    return 0
