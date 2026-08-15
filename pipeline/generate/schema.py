"""S2 structural gate: model output is checked BEFORE anything touches disk.

Per-type field and answer checks are delegated to verify.validate so S2 and
S4 enforce the exact same rules — a section that passes here also passes
`ders doctor`. On failure the collected reasons are raised as one
SectionInvalid message, which modules.py feeds back to the model verbatim.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..common import Issue
from ..verify import validate
from .client import GenerationError

CHECKPOINT_QUESTION_TYPES = {"quiz", "multi", "fill"}
# Model output never carries computed fields; they are minted later by
# runcode (expectedOutput) and resolve (box, _target).
STRIP_COMPUTED = ("expectedOutput", "box", "_target")
MAX_FEEDBACK_ITEMS = 8  # enough to fix everything in one retry, not a wall


class SectionInvalid(GenerationError):
    """Model output rejected; the message goes back to the model on retry."""


def _clean(block: dict) -> None:
    for key in STRIP_COMPUTED:
        block.pop(key, None)
    if block.get("type") == "img":
        block.pop("src", None)  # src is minted by the chart renderer at build


def validate_section(
    section,
    payload: Any,
    *,
    course_dir: Path,
    hunt_index: dict[tuple[str, int], list[str]] | None = None,
) -> list[dict]:
    """Return the section's blocks, normalised in place, or raise SectionInvalid."""
    if not isinstance(payload, dict) or not isinstance(payload.get("blocks"), list):
        raise SectionInvalid('çıktı {"blocks": [...]} şeklinde bir nesne olmalı')
    blocks: list[Any] = payload["blocks"]
    errs: list[str] = []
    if not blocks and section.SECTION != "walkthrough":
        errs.append("bölüm boş olamaz")
    allowed = set(section.ALLOWED)
    issues: list[Issue] = []
    checkpoints = 0

    for i, block in enumerate(blocks):
        where = f"{section.SECTION} #{i}"
        if not isinstance(block, dict):
            errs.append(f"{where}: blok bir nesne değil")
            continue
        btype = block.get("type")
        if btype not in allowed:
            errs.append(f"{where}: {btype!r} bu bölümde yasak "
                        f"(izinli: {', '.join(section.ALLOWED)})")
            continue
        _clean(block)

        if btype in ("paperPage", "hotspotHunt"):
            try:
                block["page"] = int(block.get("page"))
            except (TypeError, ValueError):
                errs.append(f"{where}: page tam sayı olmalı")
                continue
        if btype == "paperPage":
            for h in block.get("hotspots") or []:
                if not isinstance(h, dict) or not h.get("id") \
                        or not str(h.get("search", "")).strip():
                    errs.append(f"{where}: her hotspot'ta id ve sayfadan birebir "
                                f"alıntı bir `search` olmalı")
                    break
                h.pop("box", None)
        elif btype == "img" and not isinstance(block.get("chartSpec"), dict):
            errs.append(f"{where}: img yalnız chartSpec ile üretilir, src verme")
            continue
        elif btype == "hotspotHunt":
            key = (str(block.get("paper")), block["page"])
            ids = (hunt_index or {}).get(key, [])
            if str(block.get("answerId", "")) not in ids:
                errs.append(f"{where}: answerId, availableHotspots içinden olmalı "
                            f"({key[0]} s.{key[1]}: {ids or 'hiç yok'})")
                continue

        validate._check_block(block, where, course_dir, issues)
        if btype == "checkpoint":
            checkpoints += 1
            for qi, q in enumerate(block.get("questions") or []):
                qtype = q.get("type") if isinstance(q, dict) else None
                if qtype not in CHECKPOINT_QUESTION_TYPES:
                    errs.append(f"{where}.cp{qi}: checkpoint sorusu quiz/multi/fill "
                                f"olmalı ({qtype!r} değil)")
                    continue
                _clean(q)
                validate._check_block(q, f"{where}.cp{qi}", course_dir, issues)
        if validate._dia_drift(block):
            errs.append(f"{where}: Türkçe ASCII yazılmış — ç ğ ı ö ş ü harflerini kullan")

    if section.SECTION == "mechanical" and checkpoints != 1:
        errs.append(f"tam 1 checkpoint gerekli (şu an {checkpoints}) ve bölümün "
                    f"SON bloğu olmalı")
    errs.extend(f"{x.where}: {x.msg}" for x in issues if x.level == "error")
    if errs:
        raise SectionInvalid("; ".join(errs[:MAX_FEEDBACK_ITEMS]))
    return blocks
