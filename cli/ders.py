#!/usr/bin/env python3
"""ders — the course engine's command line.

Study-time commands (serve, stats, import-legacy) are standard library
only; nothing here phones anywhere but 127.0.0.1.

    ders new <slug> --title "..."      scaffold an empty course
    ders add <slug> [files...]         drop sources in, run S0 ingest
    ders gen <slug>                    S1 outline (approval gate) + S2 modules
    ders build <slug>                  resolve + verify + write content/
    ders doctor <slug>                 audit a course, write nothing
    ders serve [--port 8642]           serve engine + all courses + API
    ders stats [slug] [--days 14]      real engaged-time numbers, terminal bars
    ders review [--limit N]            due FSRS cards in the terminal
    ders import-legacy dump.json       import a browser localStorage dump

Build-time commands (add/build/doctor) lazily import pipeline/, which needs
the uv environment: run those as `uv run ./ders ...`.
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


# ---------------------------------------------------------------- add/build/doctor

def _course_dir(args) -> Path | None:
    base = Path(args.courses_dir) if getattr(args, "courses_dir", None) else COURSES_DIR
    course_dir = base / args.slug
    if not course_dir.is_dir():
        print(f"HATA: kurs yok: {course_dir}", file=sys.stderr)
        return None
    return course_dir


def _print_issues(issues) -> tuple[int, int]:
    n_err = n_warn = 0
    for issue in issues:
        print(str(issue))
        if issue.level == "error":
            n_err += 1
        else:
            n_warn += 1
    return n_err, n_warn


def cmd_add(args) -> int:
    course_dir = _course_dir(args)
    if course_dir is None:
        return 1
    try:
        from pipeline.ingest.manifest import build_manifest
    except ImportError as err:
        print(f"HATA: pipeline bağımlılıkları eksik ({err}) — `uv run ./ders add ...`",
              file=sys.stderr)
        return 1
    sources = course_dir / "sources"
    sources.mkdir(exist_ok=True)
    import shutil
    for f in args.files:
        src = Path(f)
        if not src.is_file():
            print(f"HATA: dosya yok: {src}", file=sys.stderr)
            return 1
        shutil.copy2(src, sources / src.name)
        print(f"+ sources/{src.name}")
    manifest = build_manifest(course_dir)
    for record in manifest["sources"]:
        pages = f" ({record['pages']} sayfa)" if record.get("pages") else ""
        print(f"  {record['id']:<24} {record['kind']}{pages}")
    for name in manifest.get("skipped", []):
        print(f"  ! desteklenmeyen tür, atlandı: {name}")
    print(f"{len(manifest['sources'])} kaynak hazır → şimdi: ders build {args.slug}")
    return 0


def cmd_gen(args) -> int:
    course_dir = _course_dir(args)
    if course_dir is None:
        return 1
    try:
        from pipeline.generate.client import OpenAICompatibleClient, TokenBudget
        from pipeline.generate.modules import generate_modules
        from pipeline.generate.outline import ensure_outline
    except ImportError as err:
        print(f"HATA: pipeline bağımlılıkları eksik ({err}) — `uv run ./ders gen ...`",
              file=sys.stderr)
        return 1
    client = OpenAICompatibleClient.from_environment()
    if client is None:
        print("Not: DERS_LLM_API_KEY / DERS_LLM_BASE_URL ayarlı değil — "
              "deterministik taslak + stub üretilecek. Alternatif: modules/*.json "
              "dosyalarını Claude Code'a yazdır (bkz. CLAUDE.md), doctor/build kapıları "
              "aynı şekilde çalışır.")
    budget = TokenBudget(args.budget_tokens)
    try:
        outline_result = ensure_outline(course_dir, client=client, budget=budget,
                                        approve=args.approve_outline)
    except FileNotFoundError:
        print(f"HATA: kaynak manifestosu yok — önce: ders add {args.slug}", file=sys.stderr)
        return 1
    if not outline_result.approved:
        print(f"Taslak hazır: {outline_result.path}")
        print(f"İncele, sonra onayla: ders gen {args.slug} --approve-outline")
        return 1
    report = generate_modules(course_dir, outline_result.outline,
                              client=client, budget=budget, force=args.force)
    _print_issues(report.issues)
    for mid in report.written:
        mark = " (needsHuman)" if mid in report.needs_human else ""
        print(f"+ modules/{mid}.json{mark}")
    for mid in report.skipped:
        print(f"= modules/{mid}.json korundu (üzerine yazmak için --force)")
    if report.budget.get("limit") is not None:
        print(f"bütçe: {report.budget['charged']}/{report.budget['limit']} "
              f"({len(report.budget['skipped'])} atlandı)")
    print(f"{len(report.written)} modül üretildi → şimdi: ders build {args.slug}")
    return 0


def cmd_build(args) -> int:
    course_dir = _course_dir(args)
    if course_dir is None:
        return 1
    try:
        from pipeline.build import build_course
    except ImportError as err:
        print(f"HATA: pipeline bağımlılıkları eksik ({err}) — `uv run ./ders build ...`",
              file=sys.stderr)
        return 1
    result = build_course(course_dir, run_code=not args.no_run_code,
                          prefer_runner=args.runner)
    n_err, n_warn = _print_issues(result.issues)
    if result.built:
        manifest = result.manifest
        print(f"derlendi: {len(manifest['modules'])} modül, "
              f"{len(manifest['imgSizes'])} görsel, {manifest['buildStamp']} "
              f"({n_warn} uyarı)")
        return 0
    print(f"DERLENEMEDİ: {n_err} hata, {n_warn} uyarı — content/ değişmedi",
          file=sys.stderr)
    return 1


def cmd_doctor(args) -> int:
    course_dir = _course_dir(args)
    if course_dir is None:
        return 1
    try:
        from pipeline.build import doctor_course
    except ImportError as err:
        print(f"HATA: pipeline bağımlılıkları eksik ({err}) — `uv run ./ders doctor ...`",
              file=sys.stderr)
        return 1
    issues = doctor_course(course_dir)
    n_err, n_warn = _print_issues(issues)
    print(f"özet: {n_err} hata, {n_warn} uyarı")
    return 1 if n_err else 0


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


# ---------------------------------------------------------------- review

def cmd_review(args) -> int:
    from cli.review import run_review
    courses_dir = Path(args.courses_dir) if args.courses_dir else COURSES_DIR
    return run_review(ROOT, courses_dir, DB_PATH, limit=args.limit)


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

    p = sub.add_parser("add", help="kaynak dosyaları kursa kopyala, S0 ingest çalıştır")
    p.add_argument("slug")
    p.add_argument("files", nargs="*", help="PDF/xlsx/md/py... (boşsa sadece yeniden tara)")
    p.add_argument("--courses-dir")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("gen", help="S1 taslak (onay kapısı) + S2 modül üretimi")
    p.add_argument("slug")
    p.add_argument("--courses-dir")
    p.add_argument("--approve-outline", action="store_true",
                   help="outline.json'u onayla — üretim ancak onaydan sonra başlar")
    p.add_argument("--budget-tokens", type=int,
                   help="sert token tavanı; aşılacak istekler hiç gönderilmez")
    p.add_argument("--force", action="store_true",
                   help="var olan modules/*.json dosyalarının üzerine yaz")
    p.set_defaults(fn=cmd_gen)

    p = sub.add_parser("build", help="kursu derle: resolve + verify + content/")
    p.add_argument("slug")
    p.add_argument("--courses-dir")
    p.add_argument("--no-run-code", action="store_true",
                   help="code çözümlerini çalıştırma (hızlı ama expectedOutput güncellenmez)")
    p.add_argument("--runner", choices=["node", "python"], default="node")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("doctor", help="kursu denetle, hiçbir şey yazma")
    p.add_argument("slug")
    p.add_argument("--courses-dir")
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("serve", help="motoru ve kursları 127.0.0.1'de sun")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--courses-dir", help="courses/ yerine başka dizin (ör. test fixture'ları)")
    p.add_argument("--verbose", action="store_true", help="istekleri logla")
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("stats", help="gerçek çalışma süreleri")
    p.add_argument("slug", nargs="?")
    p.add_argument("--days", type=int, default=14)
    p.set_defaults(fn=cmd_stats)

    p = sub.add_parser("review", help="vadesi gelen FSRS kartlarını terminalde tekrar et")
    p.add_argument("--limit", type=int, help="en fazla N kart")
    p.add_argument("--courses-dir")
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("import-legacy", help="tarayıcı localStorage dökümünü içe aktar")
    p.add_argument("dump", help="JSON dosyası: copy(JSON.stringify(localStorage))")
    p.add_argument("--slug", default="legacy", help="tek-kurs eski blob için hedef slug")
    p.set_defaults(fn=cmd_import_legacy)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
