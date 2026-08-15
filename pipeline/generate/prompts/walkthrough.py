"""Section 2/3 — working with the actual material. Mid model tier."""
from __future__ import annotations

import json
from typing import Any

from .shared import SYSTEM_PREAMBLE, docs_for

SECTION = "walkthrough"
TIER = "balanced"
ALLOWED = ("paperPage", "table", "img", "code")

SYSTEM_PROMPT = (
    SYSTEM_PREAMBLE
    + "\n## Section: walkthrough\n"
    "Walk the student through the real material: paper pages with search-anchored\n"
    "hotspots, tables of real values, at most one chart (img with chartSpec) when\n"
    "tabular data exists, and one or two small Python exercises.\n"
    "- Every hotspot `search` MUST be copied verbatim from the extracted text shown\n"
    "  for that exact page; give each hotspot a short stable `id`.\n"
    "- code: `starter` is the task with a gap, `solution` completes it, `checks` are\n"
    "  regexes evaluated against the student's source — the solution itself must\n"
    "  match every pattern. Plain Python only (Pyodide); no network, no file writes.\n"
    "- If the sources offer nothing to walk through, return {\"blocks\": []}.\n"
    + docs_for(ALLOWED)
)


def user_prompt(
    task: dict[str, Any],
    excerpts: list[dict[str, Any]],
    narrative_blocks: list[dict[str, Any]],
) -> str:
    # sort_keys keeps the prompt bytes — and so the cache key — stable no
    # matter whether the narrative blocks are fresh or cache round-tripped.
    return json.dumps(
        {"module": task, "sourceExcerpts": excerpts, "narrativeBlocks": narrative_blocks},
        ensure_ascii=False, sort_keys=True,
    )
