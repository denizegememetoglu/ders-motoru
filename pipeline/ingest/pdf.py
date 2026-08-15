"""S0 PDF ingest: page PNGs for the paper viewer + per-page text for S1/S3.

Page images go straight into the course's content/ tree (they are derived,
deterministic assets the engine serves as img/papers/<stem>/pNN.png). The
extracted text goes to sources/.extracted/<stem>.json so the outline stage
and the hotspot resolver can work without re-opening the PDF.
"""
from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from ..common import write_json_atomic
from .types import PREVIEW_CHARS, SourceRecord, file_sha256

DPI = 130  # legibility/size sweet spot measured on the prototype


def ingest_pdf(pdf_path: Path, course_dir: Path, dpi: int = DPI) -> SourceRecord:
    stem = pdf_path.stem
    pages_dir = course_dir / "content" / "img" / "papers" / stem
    pages_dir.mkdir(parents=True, exist_ok=True)
    extracted_rel = f"sources/.extracted/{stem}.json"

    texts: list[str] = []
    with fitz.open(pdf_path) as doc:
        for i, page in enumerate(doc, 1):
            texts.append(page.get_text())
            pix = page.get_pixmap(dpi=dpi)
            pix.save(pages_dir / f"p{i:02d}.png")
        page_count = doc.page_count

    write_json_atomic(course_dir / extracted_rel,
                      {"stem": stem, "dpi": dpi, "pages": texts})
    preview = next((t.strip() for t in texts if t.strip()), "")
    return SourceRecord(
        id=stem, path=str(pdf_path.relative_to(course_dir)), kind="pdf",
        sha256=file_sha256(pdf_path), pages=page_count,
        textPreview=" ".join(preview.split())[:PREVIEW_CHARS],
        extracted=extracted_rel)
