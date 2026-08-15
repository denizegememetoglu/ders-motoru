"""S1: propose and explicitly approve a course outline before generation."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from .client import ContentCache, GenerationError, OpenAICompatibleClient, TokenBudget


OUTLINE_SYSTEM_PROMPT = """You design an offline study course from extracted source material.
Return JSON only. Never invent facts, measurements, citations, or source locations. Every
module must name its sourceIds and contain a positive integer estMinutes. Organise the
course for understanding and recall, not merely document order. If material is insufficient,
say so in `notes` and set needsHuman true. This is an outline only: do not emit lesson blocks.
"""


class OutlineNeedsApproval(RuntimeError):
    """The human gate between S1 and the token-expensive module stage."""


@dataclass(frozen=True)
class OutlineResult:
    outline: dict[str, Any]
    path: Path
    created: bool
    cache_hit: bool

    @property
    def approved(self) -> bool:
        return bool(self.outline.get("approved"))


def _read_manifest(course_dir: Path) -> tuple[dict[str, Any], str]:
    path = course_dir / "sources" / "manifest.json"
    if not path.is_file():
        raise FileNotFoundError(f"source manifest not found: {path}")
    raw = path.read_bytes()
    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid source manifest: {path}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("source manifest must be an object")
    return manifest, sha256(raw).hexdigest()


def _records(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    values = manifest.get("sources") or manifest.get("files") or []
    if isinstance(values, dict):
        values = list(values.values())
    return [x for x in values if isinstance(x, dict)]


def _record_id(record: dict[str, Any], index: int) -> str:
    return str(record.get("id") or record.get("sourceId") or record.get("path") or f"source-{index + 1}")


def _record_label(record: dict[str, Any], index: int) -> str:
    raw = str(record.get("name") or record.get("path") or _record_id(record, index))
    return Path(raw).stem.replace("_", " ").replace("-", " ").strip().title() or f"Source {index + 1}"


def _inventory(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for index, record in enumerate(_records(manifest)):
        result.append(
            {
                "id": _record_id(record, index),
                "name": _record_label(record, index),
                "kind": record.get("kind") or record.get("type") or Path(str(record.get("path", ""))).suffix.lstrip("."),
                "summary": str(record.get("summary") or record.get("textPreview") or record.get("preview") or "")[:1800],
            }
        )
    return result


def _heuristic_outline(course_dir: Path, inventory: list[dict[str, Any]], source_hash: str) -> dict[str, Any]:
    title = str(course_dir.name).replace("-", " ").replace("_", " ").title()
    modules: list[dict[str, Any]] = []
    if not inventory:
        modules.append(
            {
                "id": "m01",
                "num": 1,
                "title": "Source material needed",
                "learningObjectives": ["Add source material before generating this course."],
                "sourceIds": [],
                "estMinutes": 15,
                "needsHuman": True,
            }
        )
    else:
        for index, item in enumerate(inventory, 1):
            modules.append(
                {
                    "id": f"m{index:02d}",
                    "num": index,
                    "title": item["name"],
                    "learningObjectives": [
                        f"Explain the main ideas in {item['name']}.",
                        "Identify the evidence that supports the key claims.",
                    ],
                    "sourceIds": [item["id"]],
                    "estMinutes": 30,
                    "needsHuman": True,
                }
            )
    return {
        "version": 1,
        "course": course_dir.name,
        "sourceHash": source_hash,
        "title": title,
        "approved": False,
        "needsHuman": True,
        "notes": "A deterministic draft was created because no build-time LLM is configured.",
        "modules": modules,
    }


def _validate_outline(value: Any, course_dir: Path, source_hash: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise GenerationError("outline must be an object")
    modules = value.get("modules")
    if not isinstance(modules, list) or not modules:
        raise GenerationError("outline must include a non-empty modules array")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, module in enumerate(modules, 1):
        if not isinstance(module, dict):
            raise GenerationError(f"outline module {index} must be an object")
        mid = str(module.get("id") or f"m{index:02d}")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", mid) or mid in seen:
            raise GenerationError(f"outline module {index} has an invalid or duplicate id")
        seen.add(mid)
        title = str(module.get("title") or "").strip()
        objectives = module.get("learningObjectives") or module.get("objectives")
        source_ids = module.get("sourceIds") or module.get("sources") or []
        try:
            minutes = int(module.get("estMinutes"))
        except (TypeError, ValueError) as exc:
            raise GenerationError(f"outline module {mid} is missing estMinutes") from exc
        if not title or not isinstance(objectives, list) or not objectives or minutes <= 0:
            raise GenerationError(f"outline module {mid} is incomplete")
        normalized.append(
            {
                "id": mid,
                "num": index,
                "title": title,
                "learningObjectives": [str(x).strip() for x in objectives if str(x).strip()],
                "sourceIds": [str(x) for x in source_ids],
                "estMinutes": minutes,
                "needsHuman": bool(module.get("needsHuman", False)),
            }
        )
    if any(not x["learningObjectives"] for x in normalized):
        raise GenerationError("every outline module needs a learning objective")
    return {
        "version": 1,
        "course": course_dir.name,
        "sourceHash": source_hash,
        "title": str(value.get("title") or course_dir.name).strip(),
        "approved": False,
        "needsHuman": bool(value.get("needsHuman", False)),
        "notes": str(value.get("notes") or "").strip(),
        "modules": normalized,
    }


def ensure_outline(
    course_dir: Path,
    *,
    client: OpenAICompatibleClient | None,
    budget: TokenBudget,
    approve: bool = False,
) -> OutlineResult:
    """Create/reuse S1 output, optionally recording an explicit CLI approval."""
    course_dir = course_dir.resolve()
    manifest, source_hash = _read_manifest(course_dir)
    path = course_dir / "outline.json"
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = None
        if isinstance(existing, dict) and existing.get("sourceHash") == source_hash:
            if approve and not existing.get("approved"):
                existing["approved"] = True
                existing["approvedAt"] = "explicit-cli-approval"
                path.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return OutlineResult(existing, path, created=False, cache_hit=False)

    inventory = _inventory(manifest)
    cache = ContentCache(course_dir)
    candidate: dict[str, Any]
    cache_hit = False
    if client is None:
        candidate = _heuristic_outline(course_dir, inventory, source_hash)
    else:
        user_prompt = json.dumps(
            {
                "course": course_dir.name,
                "sourceInventory": inventory,
                "output": {
                    "title": "course title",
                    "notes": "limitations or open questions",
                    "needsHuman": False,
                    "modules": [
                        {
                            "id": "m01",
                            "title": "short title",
                            "learningObjectives": ["observable objective"],
                            "sourceIds": ["source id"],
                            "estMinutes": 30,
                            "needsHuman": False,
                        }
                    ],
                },
            },
            ensure_ascii=False,
        )
        key = ContentCache.key("outline-v1", source_hash, OUTLINE_SYSTEM_PROMPT, client.models["cheap"], user_prompt)
        cached = cache.get("outline", key)
        if isinstance(cached, dict):
            candidate, cache_hit = cached, True
        else:
            body = client.make_request(
                tier="cheap",
                system_prompt=OUTLINE_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                max_output_tokens=2200,
            )
            estimate = TokenBudget.estimate(body, 2200)
            if not budget.charge_or_skip(estimate, "outline"):
                candidate = _heuristic_outline(course_dir, inventory, source_hash)
                candidate["notes"] = "Token budget stopped the outline request before it was sent."
            else:
                result = client.call_json(body)
                candidate = result.payload
                cache.put("outline", key, candidate)
    try:
        outline = _validate_outline(candidate, course_dir, source_hash)
    except GenerationError as exc:
        # A malformed model draft must not strand S1: fall back to the
        # deterministic outline and record why, instead of crashing.
        fallback = _heuristic_outline(course_dir, inventory, source_hash)
        fallback["notes"] = f"Model taslağı doğrulanamadı ({exc}); deterministik taslak yazıldı."
        outline = _validate_outline(fallback, course_dir, source_hash)
    if approve:
        outline["approved"] = True
        outline["approvedAt"] = "explicit-cli-approval"
    path.write_text(json.dumps(outline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return OutlineResult(outline, path, created=True, cache_hit=cache_hit)


def require_approved_outline(result: OutlineResult) -> dict[str, Any]:
    if not result.approved:
        raise OutlineNeedsApproval(
            f"Outline written to {result.path}. Review it, then rerun with --approve-outline; "
            "generation has not started."
        )
    return result.outline
