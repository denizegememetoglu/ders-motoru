"""S3: turn authored `search` strings into real, clickable page coordinates.

The algorithm is a direct port of the prototype's verified resolver
(287/287 hotspots on real papers): exact search → whitespace-normalised
retry → longest prefix/suffix fallback (for line-break hyphenation the PDF
introduced) → same-line-cluster union → 0–1 normalised [x, y, w, h].

The model NEVER supplies coordinates — only the quoted text. If the text
cannot be found, that is a build error, not a guess.
"""
from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from ..common import Issue

MIN_FALLBACK_CHARS = 12  # shorter fragments match everywhere → false positives


class PaperResolver:
    """Caches open PDFs for one course; use as a context manager."""

    def __init__(self, pdf_dir: Path):
        self.pdf_dir = Path(pdf_dir)
        self._docs: dict[str, fitz.Document] = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self) -> None:
        for doc in self._docs.values():
            doc.close()
        self._docs.clear()

    def has_paper(self, stem: str) -> bool:
        return stem in self._docs or (self.pdf_dir / f"{stem}.pdf").is_file()

    def _doc(self, stem: str) -> fitz.Document:
        if stem not in self._docs:
            self._docs[stem] = fitz.open(self.pdf_dir / f"{stem}.pdf")
        return self._docs[stem]

    def page_count(self, stem: str) -> int:
        return self._doc(stem).page_count

    def resolve(self, stem: str, pageno: int, needle: str) -> tuple[list[float] | None, str]:
        """Find `needle` on 1-based page `pageno`; return (box, status).
        box is normalised [x, y, w, h]; status 'ok' | 'AMBIGUOUS' |
        'KISALTILDI (...)' | 'MISS' | an error string."""
        doc = self._doc(stem)
        if not (1 <= pageno <= doc.page_count):
            return None, "sayfa aralığı dışında"
        page = doc[pageno - 1]
        rects = page.search_for(needle)
        if not rects:
            rects = page.search_for(" ".join(needle.split()))
        used_fallback = None
        if not rects:
            # Line-break hyphenation ("de-\nviation") or doubled spaces make
            # the exact string unfindable. Try the longest prefix/suffix.
            words = " ".join(needle.split()).split(" ")
            candidates = []
            for k in range(len(words) - 1, 2, -1):
                candidates.append((" ".join(words[:k]), f"ilk {k} kelime"))
                candidates.append((" ".join(words[-k:]), f"son {k} kelime"))
            for cand, how in candidates:
                if "-" in cand or len(cand) < MIN_FALLBACK_CHARS:
                    continue
                hit = page.search_for(cand)
                if hit:
                    rects, used_fallback = hit, how
                    break
        if not rects:
            return None, "MISS"

        # Keep only the hits that continue on consecutive lines from the
        # first one — a phrase wraps, a repeated word appears everywhere.
        rects = sorted(rects, key=lambda r: (round(r.y0, 1), r.x0))
        cluster = [rects[0]]
        for r in rects[1:]:
            prev = cluster[-1]
            line_h = max(prev.height, r.height)
            if r.y0 - prev.y1 < 0.6 * line_h and r.y0 - prev.y0 < 1.8 * line_h:
                cluster.append(r)
            else:
                break
        box = cluster[0]
        for extra in cluster[1:]:
            box |= extra
        pr = page.rect
        out = [round(box.x0 / pr.width, 5), round(box.y0 / pr.height, 5),
               round(box.width / pr.width, 5), round(box.height / pr.height, 5)]
        if used_fallback:
            return out, f"KISALTILDI ({used_fallback})"
        return out, "AMBIGUOUS" if len(cluster) < len(rects) else "ok"


def resolve_module(module: dict, resolver: PaperResolver, issues: list[Issue]) -> None:
    """Mutates the module: hotspot `search` → `box`, hunt `answerId` →
    `_target`. Every failure is appended to `issues` as an error."""
    name = module.get("id", "?")
    hs_index: dict[tuple[str, int, str], list[float]] = {}

    for i, block in enumerate(module.get("blocks", [])):
        if not isinstance(block, dict) or block.get("type") != "paperPage":
            continue
        where = f"{name} #{i} (paperPage)"
        stem, pageno = str(block.get("paper", "")), int(block.get("page", 0))
        needs_pdf = any(str(h.get("search", "")).strip() for h in block.get("hotspots", []))
        if needs_pdf and not resolver.has_paper(stem):
            issues.append(Issue("error", where, f"kaynak PDF yok: sources/{stem}.pdf"))
            continue
        for h in block.get("hotspots", []):
            needle = str(h.get("search", "")).strip()
            if not needle:
                # No search and no box is a legal degrade: the engine lists
                # such hotspots in the "Bu sayfada ayrıca" callout instead of
                # drawing a pin. Built courses carry literal boxes, no search.
                if "box" not in h:
                    issues.append(Issue("warn", where,
                                        f"hotspot {h.get('id')!r} kutusuz — pin yerine "
                                        f"'bu sayfada ayrıca' listesinde çıkacak"))
                continue
            box, status = resolver.resolve(stem, pageno, needle)
            if box is None:
                h.pop("box", None)
                issues.append(Issue("error", where,
                                    f"hotspot çözülemedi ({status}): {needle[:70]!r}"))
                continue
            h["box"] = box
            if status != "ok":
                issues.append(Issue("warn", where, f"{status}: {needle[:50]!r}"))
        for h in block.get("hotspots", []):
            if "box" in h and h.get("id"):
                hs_index[(stem, pageno, str(h["id"]))] = h["box"]

    for i, block in enumerate(module.get("blocks", [])):
        if not isinstance(block, dict) or block.get("type") != "hotspotHunt":
            continue
        where = f"{name} #{i} (hotspotHunt)"
        if "_target" in block and "answerId" not in block:
            continue  # hand-built fixture with a literal target
        key = (str(block.get("paper", "")), int(block.get("page", 0)),
               str(block.get("answerId", "")))
        box = hs_index.get(key)
        if box:
            block["_target"] = box
        else:
            block.pop("_target", None)
            issues.append(Issue("error", where,
                                f"answerId {block.get('answerId')!r} bu sayfada çözülmüş "
                                f"bir hotspot'a denk gelmiyor"))
