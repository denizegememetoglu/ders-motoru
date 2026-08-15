"""S0 plain text / markdown / code ingest — the file itself is the extract."""
from __future__ import annotations

from pathlib import Path

from .types import PREVIEW_CHARS, SourceRecord, file_sha256

CODE_SUFFIXES = {".py", ".js", ".mjs", ".ts", ".sh", ".sql", ".r", ".jl", ".c", ".cpp"}


def ingest_text(path: Path, course_dir: Path) -> SourceRecord:
    kind = "code" if path.suffix.lower() in CODE_SUFFIXES else "text"
    try:
        body = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        body = path.read_text(encoding="utf-8", errors="replace")
    preview = body if kind == "code" else " ".join(body.split())
    return SourceRecord(
        id=path.stem, path=str(path.relative_to(course_dir)), kind=kind,
        sha256=file_sha256(path), textPreview=preview[:PREVIEW_CHARS],
        meta={"chars": len(body)})
