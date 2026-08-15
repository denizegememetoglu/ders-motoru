"""S2: generate module lesson blocks in three tier-routed sections.

Per module: narrative (max tier) → walkthrough (balanced) → mechanical
(cheap, grounded in the first two). Each section gets MAX_ATTEMPTS calls —
validation failures are fed back to the model — and then degrades to a stub
with needsHuman instead of stopping the whole course.

Existing files under modules/ are the author's; they are never overwritten
unless force=True.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from ..common import Issue, write_json_atomic
from .client import ContentCache, GenerationError, OpenAICompatibleClient, TokenBudget
from .prompts import mechanical, narrative, walkthrough
from .schema import SectionInvalid, validate_section

MAX_ATTEMPTS = 3  # one call + two corrective retries per section
MAX_OUTPUT_TOKENS = {"narrative": 3500, "walkthrough": 3500, "mechanical": 3000}
EXCERPT_CHARS = 12000  # per module; bounds the largest prompt


@dataclass
class GenerationReport:
    written: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)      # existing files kept
    needs_human: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    budget: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------- excerpts

def _load_records(course_dir: Path) -> list[dict]:
    path = course_dir / "sources" / "manifest.json"
    if not path.is_file():
        return []
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return [r for r in manifest.get("sources", []) if isinstance(r, dict)]


def _excerpts(course_dir: Path, records: list[dict], source_ids: set[str]) -> list[dict]:
    """What the model is allowed to know: per-page PDF text (pages numbered,
    so `search` strings and page references stay honest), sheet headers with
    sample rows for tabular data, otherwise the ingest preview."""
    chosen = [r for r in records if r.get("id") in source_ids] or records
    per_source = max(1500, EXCERPT_CHARS // max(1, len(chosen)))
    out = []
    for record in chosen:
        entry: dict[str, Any] = {"id": record.get("id"), "kind": record.get("kind")}
        data = None
        extracted = record.get("extracted")
        if extracted and (course_dir / extracted).is_file():
            try:
                data = json.loads((course_dir / extracted).read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = None
        if isinstance(data, dict) and isinstance(data.get("pages"), list):
            pages = data["pages"]
            per_page = max(400, per_source // max(1, len(pages)))
            entry["pages"] = [{"page": i + 1, "text": str(t)[:per_page]}
                              for i, t in enumerate(pages)]
        elif isinstance(data, dict) and isinstance(data.get("sheets"), dict):
            entry["sheets"] = {
                name: {"headers": sheet.get("headers", []),
                       "rowCount": len(sheet.get("rows", [])),
                       "sampleRows": sheet.get("rows", [])[:12]}
                for name, sheet in data["sheets"].items()}
        else:
            entry["preview"] = str(record.get("textPreview", ""))[:per_source]
        out.append(entry)
    return out


# ---------------------------------------------------------------- stubs

def _stub_callout(html: str) -> dict:
    return {"type": "callout", "variant": "warn", "html": html}


def _stub_narrative(task: dict) -> list[dict]:
    return [
        {"type": "h", "text": str(task.get("title") or task.get("id") or "Modül")},
        _stub_callout("<p>Bu bölüm üretilemedi; kaynağa bakıp elle yazılması gerekiyor.</p>"),
    ]


# ---------------------------------------------------------------- one section

def _call_section(section, user_prompt: str, check, *, client: OpenAICompatibleClient,
                  cache: ContentCache, budget: TokenBudget, issues: list[Issue],
                  label: str) -> list[dict] | None:
    """Return validated blocks, or None when the section must fall to a stub."""
    stage = f"module-{section.SECTION}"
    max_out = MAX_OUTPUT_TOKENS[section.SECTION]
    key = ContentCache.key("modules-v1", section.SYSTEM_PROMPT,
                           client.models[section.TIER], user_prompt)
    cached = cache.get(stage, key)
    if cached is not None:
        try:
            return check(cached)
        except SectionInvalid:
            pass  # schema evolved since this entry was written — regenerate

    body = client.make_request(tier=section.TIER, system_prompt=section.SYSTEM_PROMPT,
                               user_prompt=user_prompt, max_output_tokens=max_out)
    last = "hiç deneme yapılamadı"
    for _ in range(MAX_ATTEMPTS):
        if not budget.charge_or_skip(TokenBudget.estimate(body, max_out), label):
            issues.append(Issue("warn", label, "token bütçesi doldu — bölüm stub kaldı"))
            return None
        try:
            payload = client.call_json(body).payload
        except GenerationError as exc:
            last = str(exc)  # transport hiccup: retry the same body
            continue
        try:
            blocks = check(payload)
        except SectionInvalid as exc:
            last = str(exc)
            body = client.with_feedback(body, payload, str(exc))
            continue
        cache.put(stage, key, {"blocks": blocks})
        return blocks
    issues.append(Issue("warn", label,
                        f"{MAX_ATTEMPTS} denemede geçerli bölüm çıkmadı: {last}"))
    return None


# ---------------------------------------------------------------- one module

def _hunt_index(blocks: list[dict]) -> dict[tuple[str, int], list[str]]:
    index: dict[tuple[str, int], list[str]] = {}
    for block in blocks:
        if block.get("type") != "paperPage":
            continue
        key = (str(block.get("paper")), int(block.get("page", 0)))
        for h in block.get("hotspots") or []:
            if isinstance(h, dict) and h.get("id"):
                index.setdefault(key, []).append(str(h["id"]))
    return index


def generate_module(outline_module: dict, *, course_dir: Path, records: list[dict],
                    client: OpenAICompatibleClient, cache: ContentCache,
                    budget: TokenBudget, issues: list[Issue], is_final: bool) -> dict:
    mid = str(outline_module["id"])
    task = {k: outline_module.get(k)
            for k in ("id", "title", "learningObjectives", "estMinutes")}
    excerpts = _excerpts(course_dir, records, set(outline_module.get("sourceIds", [])))
    stubbed: list[str] = []

    blocks = _call_section(
        narrative, narrative.user_prompt(task, excerpts, is_final=is_final),
        lambda p: validate_section(narrative, p, course_dir=course_dir),
        client=client, cache=cache, budget=budget, issues=issues,
        label=f"{mid}/narrative")
    if blocks is None:
        stubbed.append("narrative")
        blocks = _stub_narrative(task)

    walk = _call_section(
        walkthrough, walkthrough.user_prompt(task, excerpts, blocks),
        lambda p: validate_section(walkthrough, p, course_dir=course_dir),
        client=client, cache=cache, budget=budget, issues=issues,
        label=f"{mid}/walkthrough")
    if walk is None:
        stubbed.append("walkthrough")
        walk = []

    lesson = blocks + walk
    hunts = _hunt_index(walk)
    mech = _call_section(
        mechanical, mechanical.user_prompt(task, lesson, hunts),
        lambda p: validate_section(mechanical, p, course_dir=course_dir, hunt_index=hunts),
        client=client, cache=cache, budget=budget, issues=issues,
        label=f"{mid}/mechanical")
    if mech is None:
        stubbed.append("mechanical")
        mech = [_stub_callout("<p>Alıştırmalar üretilemedi; elle eklenmeleri gerekiyor.</p>")]

    combined = lesson + mech
    # The gate lives on the checkpoint: it must close the module.
    ordered = ([b for b in combined if b.get("type") != "checkpoint"]
               + [b for b in combined if b.get("type") == "checkpoint"])
    module = {
        "id": mid,
        "num": outline_module.get("num"),
        "title": str(outline_module.get("title") or mid),
        "estMinutes": outline_module.get("estMinutes"),
        "blocks": ordered,
    }
    if stubbed or outline_module.get("needsHuman"):
        module["needsHuman"] = True
        if stubbed:
            module["stubSections"] = stubbed
    return module


# ---------------------------------------------------------------- the course

def generate_modules(course_dir: Path, outline: dict, *,
                     client: OpenAICompatibleClient | None, budget: TokenBudget,
                     force: bool = False) -> GenerationReport:
    course_dir = Path(course_dir).resolve()
    modules_dir = course_dir / "modules"
    modules_dir.mkdir(parents=True, exist_ok=True)
    report = GenerationReport()

    if client is None:
        target = modules_dir / "m01.json"
        if target.is_file() and not force:
            report.skipped.append("m01")
        else:
            title = str(outline.get("title") or course_dir.name)
            write_json_atomic(target, {
                "id": "m01", "num": 1, "title": title, "estMinutes": 15,
                "needsHuman": True,
                "blocks": _stub_narrative({"title": title}) + [_stub_callout(
                    "<p>Üretim için bir LLM gerekli: <code>DERS_LLM_API_KEY</code> ve "
                    "<code>DERS_LLM_BASE_URL</code> ortam değişkenlerini ayarlayıp "
                    "<code>ders gen</code> komutunu tekrar çalıştır.</p>")],
            })
            report.written.append("m01")
            report.needs_human.append("m01")
        report.budget = budget.report()
        return report

    records = _load_records(course_dir)
    cache = ContentCache(course_dir)
    outline_modules = [m for m in outline.get("modules", []) if isinstance(m, dict)]
    for index, outline_module in enumerate(outline_modules):
        mid = str(outline_module.get("id") or f"m{index + 1:02d}")
        target = modules_dir / f"{mid}.json"
        if target.is_file() and not force:
            report.skipped.append(mid)
            continue
        module = generate_module(
            outline_module, course_dir=course_dir, records=records, client=client,
            cache=cache, budget=budget, issues=report.issues,
            is_final=index == len(outline_modules) - 1)
        write_json_atomic(target, module)
        report.written.append(mid)
        if module.get("needsHuman"):
            report.needs_human.append(mid)
    report.budget = budget.report()
    return report
