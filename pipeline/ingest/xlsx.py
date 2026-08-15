"""S0 spreadsheet ingest via openpyxl (values only, formulas resolved by the
`data_only` flag when the file carries cached results).

The extraction JSON is the single source of truth the chart renderer draws
from — the model never sees or invents the numbers, it only names columns.
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from ..common import write_json_atomic
from .types import PREVIEW_CHARS, SourceRecord, file_sha256

MAX_ROWS = 5000  # a study source is a lab table, not a data lake


def ingest_xlsx(xlsx_path: Path, course_dir: Path) -> SourceRecord:
    stem = xlsx_path.stem
    extracted_rel = f"sources/.extracted/{stem}.json"
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    sheets: dict[str, dict] = {}
    try:
        for ws in wb.worksheets:
            rows_iter = ws.iter_rows(values_only=True)
            headers = [str(c) if c is not None else "" for c in next(rows_iter, [])]
            rows = []
            for row in rows_iter:
                if len(rows) >= MAX_ROWS:
                    break
                if any(c is not None for c in row):
                    rows.append(list(row))
            sheets[ws.title] = {"headers": headers, "rows": rows}
    finally:
        wb.close()

    write_json_atomic(course_dir / extracted_rel, {"stem": stem, "sheets": sheets})
    first = next(iter(sheets.values()), {"headers": [], "rows": []})
    preview_lines = [", ".join(first["headers"])] + [
        ", ".join("" if c is None else str(c) for c in row) for row in first["rows"][:12]]
    return SourceRecord(
        id=stem, path=str(xlsx_path.relative_to(course_dir)), kind="xlsx",
        sha256=file_sha256(xlsx_path),
        textPreview="\n".join(line for line in preview_lines if line)[:PREVIEW_CHARS],
        extracted=extracted_rel,
        meta={"sheets": {name: len(s["rows"]) for name, s in sheets.items()}})
