"""Shared pipeline plumbing: issue reporting and atomic JSON writes."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Issue:
    """One finding from resolve/verify. `level` is 'error' or 'warn';
    errors block the build, warns are printed and kept."""
    level: str
    where: str
    msg: str

    def __str__(self) -> str:
        mark = "X" if self.level == "error" else "!"
        return f"  {mark} {self.where}: {self.msg}"


def errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.level == "error"]


def write_json_atomic(path: Path, payload, indent: int = 1) -> None:
    """Write JSON via a same-directory temp file + rename, so a crashed build
    never leaves a half-written file the engine would then try to parse."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, indent=indent) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
