#!/usr/bin/env python3
"""ders — the course engine's command line.

Study-time commands (serve, stats, import-legacy) are standard library
only; nothing here phones anywhere but 127.0.0.1.

    ders new <slug> --title "..."      scaffold an empty course
    ders serve [--port 8642]           serve engine + all courses + API
    ders stats [slug] [--days 14]      real engaged-time numbers, terminal bars
    ders import-legacy dump.json       import a browser localStorage dump
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from store import db, migrate_legacy  # noqa: E402
from server.app import create_server  # noqa: E402

DEFAULT_PORT = 8642
DB_PATH = ROOT / "data" / "ders.db"
COURSES_DIR = ROOT / "courses"


# ---------------------------------------------------------------- new

def cmd_new(args) -> int:
    slug = args.slug
    course_dir = COURSES_DIR / slug
    content = course_dir / "content"
    if (course_dir / "course.json").exists():
        print(f"HATA: courses/{slug} zaten var", file=sys.stderr)
        return 1
    content.mkdir(parents=True)
    course = {
        "id": slug,
        "title": args.title or slug,
        "subtitle": args.subtitle or "",
        "icon": args.icon,
        "deadline": args.deadline,
    }
    (course_dir / "course.json").write_text(
        json.dumps(course, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "course": course,
        "modules": [],
        "imgSizes": {},
        "pyodide": {"packages": [], "files": []},
        "built": False,
        "buildStamp": "new",
    }
    (content / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (course_dir / "sources").mkdir()
    print(f"courses/{slug} hazır. Kaynakları courses/{slug}/sources/ altına at,")
    print("sonra: ders add / ders build (P3+P4).")
    return 0


# ---------------------------------------------------------------- serve

def cmd_serve(args) -> int:
    courses_dir = Path(args.courses_dir) if args.courses_dir else COURSES_DIR
    server = create_server(
        port=args.port, engine_dir=ROOT / "engine",
        courses_dir=courses_dir, db_path=DB_PATH, quiet=not args.verbose)
    print(f"ders motoru: http://127.0.0.1:{args.port}/  (kurslar: {courses_dir})")
    print("durdurmak için Ctrl-C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nkapatıldı")
    finally:
        server.server_close()
    return 0


# ---------------------------------------------------------------- stats

_BLOCKS = " ▁▂▃▄▅▆▇█"


def _bar(value: int, peak: int) -> str:
    if peak <= 0:
        return _BLOCKS[0]
    return _BLOCKS[min(8, round(8 * value / peak))]


def _fmt_secs(seconds: int) -> str:
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}s {m:02d}dk" if h else f"{m}dk"


def cmd_stats(args) -> int:
    if not DB_PATH.exists():
        print("Henüz veri yok — önce `ders serve` ile çalış.", file=sys.stderr)
        return 1
    conn = db.connect(DB_PATH)
    try:
        rows = db.stats(conn, course=args.slug)
        if not rows:
            print("Kayıtlı çalışma yok." + (f" ({args.slug})" if args.slug else ""))
            return 0
        for row in rows:
            days = db.day_seconds(conn, row["course"], args.days)
            peak = max((s for _, s in days), default=0)
            spark = "".join(_bar(s, peak) for _, s in days)
            print(f"■ {row['course']}")
            print(f"  bugün {_fmt_secs(row['todaySeconds'])} · toplam {_fmt_secs(row['totalSeconds'])}"
                  f" · XP bugün {row['todayXp']} / toplam {row['totalXp']}")
            print(f"  son {args.days} gün  {spark}  (tepe {_fmt_secs(peak)})")
    finally:
        conn.close()
    return 0


# ---------------------------------------------------------------- import-legacy

def cmd_import_legacy(args) -> int:
    dump_path = Path(args.dump)
    try:
        dump = json.loads(dump_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        print(f"HATA: {dump_path} okunamadı: {err}", file=sys.stderr)
        return 1
    if not isinstance(dump, dict):
        print("HATA: dump bir JSON objesi olmalı (localStorage kopyası)", file=sys.stderr)
        return 1
    conn = db.connect(DB_PATH)
    try:
        summary = migrate_legacy.import_dump(conn, dump, default_slug=args.slug)
    finally:
        conn.close()
    print(f"içe aktarıldı: {summary['states']} kurs durumu, "
          f"{summary['days']} gün sayacı, {summary['cards']} FSRS kartı")
    return 0


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ders", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new", help="boş kurs iskeleti oluştur")
    p.add_argument("slug")
    p.add_argument("--title")
    p.add_argument("--subtitle")
    p.add_argument("--icon", default="📘")
    p.add_argument("--deadline", help="ISO tarih, ör. 2026-09-01T12:00:00")
    p.set_defaults(fn=cmd_new)

    p = sub.add_parser("serve", help="motoru ve kursları 127.0.0.1'de sun")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--courses-dir", help="courses/ yerine başka dizin (ör. test fixture'ları)")
    p.add_argument("--verbose", action="store_true", help="istekleri logla")
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("stats", help="gerçek çalışma süreleri")
    p.add_argument("slug", nargs="?")
    p.add_argument("--days", type=int, default=14)
    p.set_defaults(fn=cmd_stats)

    p = sub.add_parser("import-legacy", help="tarayıcı localStorage dökümünü içe aktar")
    p.add_argument("dump", help="JSON dosyası: copy(JSON.stringify(localStorage))")
    p.add_argument("--slug", default="legacy", help="tek-kurs eski blob için hedef slug")
    p.set_defaults(fn=cmd_import_legacy)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
