"""S0 orchestrator: scan courses/<slug>/sources/, extract every supported
file, write sources/manifest.json (the exact shape outline.py reads:
{"sources": [record, ...]}).

Unchanged files (same sha256 as the previous manifest) skip re-extraction —
S0 stays cheap enough to run before every build.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..common import write_json_atomic
from .types import SourceRecord
from .pdf import ingest_pdf
from .text import CODE_SUFFIXES, ingest_text
from .types import file_sha256
from .xlsx import ingest_xlsx

TEXT_SUFFIXES = {".txt", ".md", ".rst", ".csv"}
SKIP_NAMES = {"manifest.json"}


def _previous_records(manifest_path: Path) -> dict[str, dict]:
    try:
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        return {r["path"]: r for r in old.get("sources", []) if isinstance(r, dict)}
    except (OSError, ValueError, KeyError):
        return {}


def _extract(path: Path, course_dir: Path) -> SourceRecord | None:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return ingest_pdf(path, course_dir)
    if suffix in (".xlsx", ".xlsm"):
        return ingest_xlsx(path, course_dir)
    if suffix in TEXT_SUFFIXES or suffix in CODE_SUFFIXES:
        return ingest_text(path, course_dir)
    return None  # unsupported: listed nowhere, reported by the caller


def build_manifest(course_dir: Path) -> dict:
    """Returns the manifest dict; also writes sources/manifest.json."""
    course_dir = course_dir.resolve()
    sources_dir = course_dir / "sources"
    if not sources_dir.is_dir():
        raise FileNotFoundError(f"sources/ yok: {sources_dir}")
    manifest_path = sources_dir / "manifest.json"
    previous = _previous_records(manifest_path)

    records: list[dict] = []
    skipped: list[str] = []
    seen_ids: set[str] = set()
    for path in sorted(p for p in sources_dir.iterdir() if p.is_file()):
        if path.name in SKIP_NAMES or path.name.startswith("."):
            continue
        rel = str(path.relative_to(course_dir))
        old = previous.get(rel)
        if old and old.get("sha256") == file_sha256(path):
            record_dict = old  # unchanged: keep the previous extraction
        else:
            record = _extract(path, course_dir)
            if record is None:
                skipped.append(path.name)
                continue
            record_dict = record.to_dict()
        base = record_dict["id"]
        n = 2
        while record_dict["id"] in seen_ids:  # two sources with the same stem
            record_dict = {**record_dict, "id": f"{base}-{n}"}
            n += 1
        seen_ids.add(record_dict["id"])
        records.append(record_dict)

    manifest = {"version": 1, "course": course_dir.name, "sources": records}
    if skipped:
        manifest["skipped"] = skipped
    write_json_atomic(manifest_path, manifest, indent=2)
    return manifest
