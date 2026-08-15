"""Study-time HTTP server: engine static files + course content + the
small JSON API the engine's store.js speaks.

Hard rules honoured here:
  - binds 127.0.0.1 and refuses anything else (never 0.0.0.0),
  - standard library only,
  - stores what the engine reports, computes nothing gameplay-related.

API (frozen contract with engine/src/store.js):
  GET  /healthz                 "ok"
  GET  /api/courses             {courses: [{slug,title,subtitle,icon,deadline}]}
  GET  /api/state/<slug>        {state: <blob|null>}
  POST /api/event               {events: [...]} → {ok, stored}
  GET  /api/stats[?course=&since=]  {courses: [{course,todaySeconds,...}]}
  GET  /api/fsrs/due            {due: [{id,course,card}], knownIds: [...]}
  POST /api/fsrs/review         {id,course,rating,card,log} → {ok}
Static:
  /c/<slug>/**  → <courses_dir>/<slug>/content/**
  /**           → <engine_dir>/**   (/ → index.html)
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from store import db

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".zip": "application/zip",
    ".pdf": "application/pdf",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".ogg": "audio/ogg",
}
MAX_BODY = 8 * 1024 * 1024


def course_list(courses_dir: Path) -> list[dict]:
    """Course metadata from each courses/<slug>/content/manifest.json."""
    out = []
    if not courses_dir.is_dir():
        return out
    for manifest_path in sorted(courses_dir.glob("*/content/manifest.json")):
        slug = manifest_path.parent.parent.name
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # a broken course must not take the whole list down
        meta = manifest.get("course") or {}
        out.append({
            "slug": slug,
            "title": meta.get("title") or manifest.get("title") or slug,
            "subtitle": meta.get("subtitle") or "",
            "icon": meta.get("icon") or "📘",
            "deadline": meta.get("deadline"),
        })
    return out


class Handler(BaseHTTPRequestHandler):
    # injected by create_server via functools.partial-style subclassing
    engine_dir: Path
    courses_dir: Path
    db_path: Path
    quiet: bool = False
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------ plumbing

    def log_message(self, fmt, *args):  # noqa: N802 (stdlib name)
        if not self.quiet:
            super().log_message(fmt, *args)

    def _conn(self) -> sqlite3.Connection:
        return db.connect(self.db_path)

    def _send(self, status: int, body: bytes, ctype: str, cache: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not cache:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload, status: int = 200) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json")

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(length))
        except ValueError:
            return None

    def _serve_file(self, root: Path, rel: str) -> None:
        target = (root / rel).resolve()
        try:
            target.relative_to(root.resolve())
        except ValueError:
            self._send(404, b"not found", "text/plain")
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            self._send(404, b"not found", "text/plain")
            return
        ctype = MIME.get(target.suffix.lower(), "application/octet-stream")
        # engine/vendor is immutable (pinned versions) — let the browser cache it
        cache = "vendor/" in rel
        body = target.read_bytes()
        if cache:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=86400")
            self.end_headers()
            self.wfile.write(body)
        else:
            self._send(200, body, ctype)

    # ------------------------------------------------ routes

    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        path = unquote(url.path)

        if path == "/healthz":
            self._send(200, b"ok", "text/plain")
        elif path == "/api/courses":
            self._json({"courses": course_list(self.courses_dir)})
        elif path.startswith("/api/state/"):
            slug = path[len("/api/state/"):]
            conn = self._conn()
            try:
                self._json({"state": db.get_state(conn, slug)})
            finally:
                conn.close()
        elif path == "/api/stats":
            q = parse_qs(url.query)
            course = (q.get("course") or [None])[0]
            since = (q.get("since") or [None])[0]
            since_ms = int(since) if since and since.isdigit() else None
            conn = self._conn()
            try:
                self._json({"courses": db.stats(conn, course=course, since_ms=since_ms)})
            finally:
                conn.close()
        elif path == "/api/fsrs/due":
            now_iso = datetime.now(timezone.utc).isoformat()
            conn = self._conn()
            try:
                self._json(db.fsrs_due(conn, now_iso))
            finally:
                conn.close()
        elif path.startswith("/api/"):
            self._json({"error": "bilinmeyen endpoint"}, 404)
        elif path.startswith("/c/"):
            parts = path[len("/c/"):].split("/", 1)
            if len(parts) != 2 or not parts[0] or "/" in parts[0]:
                self._send(404, b"not found", "text/plain")
                return
            self._serve_file(self.courses_dir / parts[0] / "content", parts[1])
        else:
            self._serve_file(self.engine_dir, path.lstrip("/") or "index.html")

    def do_POST(self):  # noqa: N802
        path = unquote(urlparse(self.path).path)
        payload = self._read_json()
        if payload is None:
            self._json({"error": "geçersiz JSON"}, 400)
            return

        if path == "/api/event":
            events = payload.get("events")
            if not isinstance(events, list):
                self._json({"error": "events listesi gerekli"}, 400)
                return
            conn = self._conn()
            try:
                stored = db.apply_events(conn, events)
            finally:
                conn.close()
            self._json({"ok": True, "stored": stored})
        elif path == "/api/fsrs/review":
            conn = self._conn()
            try:
                db.fsrs_review(conn, payload)
            except ValueError as err:
                self._json({"error": str(err)}, 400)
                return
            finally:
                conn.close()
            self._json({"ok": True})
        else:
            self._json({"error": "bilinmeyen endpoint"}, 404)


def create_server(port: int, engine_dir: Path, courses_dir: Path, db_path: Path,
                  host: str = "127.0.0.1", quiet: bool = False) -> ThreadingHTTPServer:
    if host != "127.0.0.1":
        raise ValueError("bu server sadece 127.0.0.1'e bağlanır — dışarı açılmaz")

    class Bound(Handler):
        pass

    Bound.engine_dir = Path(engine_dir)
    Bound.courses_dir = Path(courses_dir)
    Bound.db_path = Path(db_path)
    Bound.quiet = quiet
    return ThreadingHTTPServer((host, port), Bound)
