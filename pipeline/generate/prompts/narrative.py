"""Section 1/3 — the teaching voice. Runs on the strongest model tier."""
from __future__ import annotations

import json
from typing import Any

from .shared import SYSTEM_PREAMBLE, docs_for

SECTION = "narrative"
TIER = "max"
ALLOWED = ("h", "text", "callout", "steps", "formula", "sayIt", "boss")

SYSTEM_PROMPT = (
    SYSTEM_PREAMBLE
    + "\n## Section: narrative\n"
    "Teach this module's ideas: headings, explanatory prose, callouts, step lists and\n"
    "formulas. Write for understanding — motivate, explain, connect the objectives to\n"
    "the sources; do not walk the documents linearly. Include exactly one sayIt block\n"
    "for the module's single most important sentence (Turkish `tr` instruction, the\n"
    "English `en` sentence taken from the source, 3-6 scoring keywords).\n"
    "Emit one boss block ONLY when the task says \"isFinal\": true; never otherwise.\n"
    + docs_for(ALLOWED)
)


def user_prompt(task: dict[str, Any], excerpts: list[dict[str, Any]], *, is_final: bool) -> str:
    # sort_keys: the prompt (and so the cache key) must not depend on dict
    # insertion order — cached blocks round-trip through sorted JSON.
    return json.dumps(
        {"module": task, "isFinal": bool(is_final), "sourceExcerpts": excerpts},
        ensure_ascii=False, sort_keys=True,
    )
