"""S0 output shape: one record per source file.

The record is what S1 (outline) reads — it must carry enough real text for
the model to plan modules without re-opening the binaries, and a sha256 so
downstream stages can tell when a source changed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

PREVIEW_CHARS = 1800  # what outline.py forwards to the model per source


@dataclass
class SourceRecord:
    id: str                      # stable: the file stem, de-duplicated
    path: str                    # relative to the course dir
    kind: str                    # pdf | xlsx | text | code
    sha256: str
    pages: int | None = None     # pdf only
    textPreview: str = ""        # first real text, ≤ PREVIEW_CHARS
    extracted: str | None = None  # relative path of the extraction JSON
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        out = {"id": self.id, "path": self.path, "kind": self.kind, "sha256": self.sha256}
        if self.pages is not None:
            out["pages"] = self.pages
        if self.textPreview:
            out["textPreview"] = self.textPreview[:PREVIEW_CHARS]
        if self.extracted:
            out["extracted"] = self.extracted
        if self.meta:
            out["meta"] = self.meta
        return out


def file_sha256(path: Path) -> str:
    h = sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
