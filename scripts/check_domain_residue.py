#!/usr/bin/env python3
"""Residue gate: the repository must stay generic.

The engine started as a prototype built around one specific course. Names,
file names and machine paths that belong to a course must never end up in
anything this repository ships. This script greps every file git would
commit for a denylist and fails loudly on any hit.

The denylist is local to each checkout: put one substring per line in
`.residue-denylist` at the repository root (the file is gitignored, lines
starting with # are comments). Absolute home paths are always denied.

Run: python3 scripts/check_domain_residue.py    (also: npm run residue)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = Path(__file__).resolve()
LOCAL_DENYLIST = ROOT / ".residue-denylist"

# LICENSE names the copyright holder, which a personal denylist would flag.
EXEMPT = {SELF, ROOT / "LICENSE"}

# Lowercase substrings that are denied in every checkout.
BUILTIN_DENYLIST = ["/home/"]

BINARY_HINT = (".png", ".jpg", ".pdf", ".woff", ".woff2", ".ttf", ".wasm", ".zip", ".ogg")


def denylist() -> list[str]:
    terms = list(BUILTIN_DENYLIST)
    if LOCAL_DENYLIST.exists():
        for line in LOCAL_DENYLIST.read_text(encoding="utf-8").splitlines():
            term = line.strip().lower()
            if term and not term.startswith("#") and term not in terms:
                terms.append(term)
    return terms


def committable_files() -> list[Path]:
    """Everything git tracks or would track (.gitignore respected)."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return [ROOT / line for line in out.splitlines() if line]


def scan(path: Path, terms: list[str]) -> list[tuple[int, str, str]]:
    if path.suffix.lower() in BINARY_HINT:
        return []
    try:
        data = path.read_bytes()
    except OSError:
        return []
    if b"\0" in data[:8192]:
        return []  # binary
    hits = []
    for lineno, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
        low = line.lower()
        for term in terms:
            if term in low:
                hits.append((lineno, term, line.strip()[:120]))
    return hits


def main() -> int:
    terms = denylist()
    total = 0
    files = 0
    for path in committable_files():
        if path in EXEMPT:
            continue
        files += 1
        for lineno, term, line in scan(path, terms):
            total += 1
            print(f"{path.relative_to(ROOT)}:{lineno}: [{term}] {line}")
    if total:
        print(f"\nHATA: {total} domain kalıntısı bulundu ({files} dosya tarandı).", file=sys.stderr)
        return 1
    print(f"temiz: {files} dosyada domain kalıntısı yok ({len(terms)} terim)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
