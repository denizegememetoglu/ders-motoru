"""Static gate for a hard rule of the project: the study-time path (server/, store/,
cli/) must be standard library only — zero third-party imports, so `ders serve`
can never be broken by (or leak through) an outside dependency."""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDY_PACKAGES = ("store", "server", "cli")
# `pipeline` is the build-time package: cli imports it lazily inside the
# add/build/doctor commands only, so serve/stats never load its 3rd-party deps.
LOCAL = set(STUDY_PACKAGES) | {"pipeline"}


def _imported_top_modules(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module.split(".")[0]


def test_study_time_code_is_stdlib_only():
    offenders = []
    checked = 0
    for package in STUDY_PACKAGES:
        for path in sorted((ROOT / package).rglob("*.py")):
            checked += 1
            for mod in _imported_top_modules(path):
                if mod not in LOCAL and mod not in sys.stdlib_module_names:
                    offenders.append(f"{path.relative_to(ROOT)}: {mod}")
    assert checked >= 5, "study-time paketleri bulunamadı — yol mu değişti?"
    assert not offenders, "study-time yolunda 3. parti import: " + ", ".join(offenders)
