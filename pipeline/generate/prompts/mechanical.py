"""Section 3/3 — practice items over the finished lesson. Cheapest tier."""
from __future__ import annotations

import json
from typing import Any

from .shared import SYSTEM_PREAMBLE, docs_for

SECTION = "mechanical"
TIER = "cheap"
ALLOWED = ("quiz", "multi", "fill", "match", "order", "flashcard", "hotspotHunt", "checkpoint")

SYSTEM_PROMPT = (
    SYSTEM_PREAMBLE
    + "\n## Section: mechanical\n"
    "Create practice for the lesson you are shown: quiz/multi/fill/match/order/flashcard\n"
    "items whose answers are directly verifiable from the lesson blocks — never from\n"
    "outside knowledge. Finish with EXACTLY ONE checkpoint block as the LAST block,\n"
    "holding 3-5 questions of type quiz, multi or fill only.\n"
    "A hotspotHunt is allowed only when the task lists availableHotspots; its paper,\n"
    "page and answerId must match one listed entry exactly.\n"
    + docs_for(ALLOWED)
)


def user_prompt(
    task: dict[str, Any],
    lesson_blocks: list[dict[str, Any]],
    hunt_index: dict[tuple[str, int], list[str]],
) -> str:
    hunts = [
        {"paper": paper, "page": page, "hotspotIds": ids}
        for (paper, page), ids in sorted(hunt_index.items())
    ]
    # sort_keys keeps the prompt bytes — and so the cache key — stable no
    # matter whether the lesson blocks are fresh or cache round-tripped.
    return json.dumps(
        {"module": task, "lessonBlocks": lesson_blocks, "availableHotspots": hunts},
        ensure_ascii=False, sort_keys=True,
    )
