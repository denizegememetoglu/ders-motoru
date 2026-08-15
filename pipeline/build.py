"""S5: assemble courses/<slug>/content/ from authored/generated modules.

Order of operations per module: ingest refresh → hotspot resolve → chart
render → static validation → real code execution. Any error stops the build
before content/ is touched — the engine never serves a half-checked course.

`doctor_course` is the same pipeline in read-only mode: it reports, writes
nothing, and is the gate the seeded-defect fixture must fail 10/10 against.
"""
from __future__ import annotations

import copy
import json
import shutil
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

from .common import Issue, errors, write_json_atomic
from .ingest.manifest import build_manifest
from .resolve.charts import resolve_charts
from .resolve.hotspots import PaperResolver, resolve_module
from .verify.runcode import CodeRunner, fill_expected_outputs
from .verify.validate import validate_module

NON_MODULE_FILES = {"manifest.json", "glossary.json"}


@dataclass
class BuildResult:
    built: bool
    issues: list[Issue] = field(default_factory=list)
    manifest: dict | None = None

    @property
    def error_count(self) -> int:
        return len(errors(self.issues))


def load_course_meta(course_dir: Path) -> dict:
    """course.json is CLI-owned truth; outline.json is the fallback title."""
    meta = {"id": course_dir.name, "title": course_dir.name, "subtitle": "",
            "icon": "📘", "deadline": None}
    course_json = course_dir / "course.json"
    if course_json.is_file():
        try:
            meta.update({k: v for k, v in json.loads(
                course_json.read_text(encoding="utf-8")).items() if k != "pyodide"})
        except ValueError:
            pass
    elif (course_dir / "outline.json").is_file():
        try:
            outline = json.loads((course_dir / "outline.json").read_text(encoding="utf-8"))
            meta["title"] = str(outline.get("title") or meta["title"])
        except ValueError:
            pass
    return meta


def _pyodide_config(course_dir: Path) -> dict:
    try:
        cfg = json.loads((course_dir / "course.json").read_text(encoding="utf-8")).get("pyodide")
        if isinstance(cfg, dict):
            return {"packages": list(cfg.get("packages") or []),
                    "files": list(cfg.get("files") or [])}
    except (OSError, ValueError):
        pass
    return {"packages": [], "files": []}


def load_modules(course_dir: Path) -> tuple[list[dict], list[Issue]]:
    """Authored drafts from modules/; falls back to built content/ so doctor
    can also audit an already-built course."""
    module_dir = course_dir / "modules"
    if not module_dir.is_dir():
        module_dir = course_dir / "content"
    issues: list[Issue] = []
    modules: list[dict] = []
    for path in sorted(module_dir.glob("*.json")):
        if path.name in NON_MODULE_FILES:
            continue
        try:
            module = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as err:
            issues.append(Issue("error", path.name, f"JSON okunamadı ({err})"))
            continue
        if isinstance(module, dict):
            module.setdefault("id", path.stem)
            modules.append(module)
        else:
            issues.append(Issue("error", path.name, "modül bir nesne değil"))
    if not modules:
        issues.append(Issue("error", module_dir.name, "hiç modül yok"))
    modules.sort(key=lambda m: (m.get("num", 99), str(m.get("id"))))
    return modules, issues


def _check_modules(modules: list[dict], course_dir: Path) -> list[Issue]:
    issues: list[Issue] = []
    with PaperResolver(course_dir / "sources") as resolver:
        for module in modules:
            resolve_module(module, resolver, issues)
            issues.extend(validate_module(module, course_dir))
    return issues


def doctor_course(course_dir: Path) -> list[Issue]:
    """Read-only: resolve + static validation on deep copies. Chart drawing
    and code execution are build steps; their statically checkable parts
    (spec fields, regexes, starter==solution) are covered by validate."""
    course_dir = course_dir.resolve()
    modules, issues = load_modules(course_dir)
    issues.extend(_check_modules([copy.deepcopy(m) for m in modules], course_dir))
    return issues


def _referenced_papers(modules: list[dict]) -> set[str]:
    stems = set()
    for module in modules:
        for block in module.get("blocks", []):
            if isinstance(block, dict) and block.get("type") in ("paperPage", "hotspotHunt"):
                stems.add(str(block.get("paper", "")))
    return {s for s in stems if s}


def _img_sizes(content_dir: Path) -> dict[str, list[int]]:
    from PIL import Image  # build-time-only dependency

    sizes = {}
    img_dir = content_dir / "img"
    if img_dir.is_dir():
        for png in sorted(img_dir.rglob("*.png")):
            with Image.open(png) as im:
                sizes[str(png.relative_to(content_dir))] = [im.width, im.height]
    return sizes


def build_course(course_dir: Path, *, run_code: bool = True,
                 prefer_runner: str = "node") -> BuildResult:
    course_dir = course_dir.resolve()
    modules, issues = load_modules(course_dir)
    if errors(issues):
        return BuildResult(False, issues)

    if (course_dir / "sources").is_dir():
        build_manifest(course_dir)  # refresh page PNGs + extracted text

    issues.extend(_check_modules(modules, course_dir))
    pyodide_cfg = _pyodide_config(course_dir)
    for module in modules:
        resolve_charts(module, course_dir, issues)
    if run_code:
        with CodeRunner(course_dir.parent.parent / "engine" / "vendor" / "pyodide",
                        prefer=prefer_runner) as runner:
            for module in modules:
                fill_expected_outputs(module, runner, course_dir, pyodide_cfg, issues)
    if errors(issues):
        return BuildResult(False, issues)

    content_dir = course_dir / "content"
    papers_dir = content_dir / "papers"
    for stem in sorted(_referenced_papers(modules)):
        src = course_dir / "sources" / f"{stem}.pdf"
        if src.is_file():
            papers_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, papers_dir / src.name)

    module_files = []
    stamp = sha256()
    for module in modules:
        filename = f"{module['id']}.json"
        write_json_atomic(content_dir / filename, module)
        module_files.append(filename)
        stamp.update(json.dumps(module, ensure_ascii=False, sort_keys=True).encode())

    manifest = {
        "course": load_course_meta(course_dir),
        "modules": module_files,
        "imgSizes": _img_sizes(content_dir),
        "pyodide": pyodide_cfg,
        "built": True,
        "buildStamp": f"sha-{stamp.hexdigest()[:12]}",
    }
    write_json_atomic(content_dir / "manifest.json", manifest)
    return BuildResult(True, issues, manifest)
