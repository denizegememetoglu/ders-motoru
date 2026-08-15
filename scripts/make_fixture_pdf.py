"""Generate the synthetic assets of tests/fixtures/course_ok.

Creates a fully invented two-page "paper" PDF, its 130 DPI page PNGs and a
small figure PNG — nothing here derives from any real source material. The
script is deterministic: same text, same layout, same boxes on every run.

It also resolves the hotspot phrases used by m01.json (the same
page.search_for approach pipeline/resolve uses) and prints the normalised
[x, y, w, h] boxes, so the committed fixture JSON can be checked against a
regeneration at any time.

Run from the repo root:  uv run python scripts/make_fixture_pdf.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "tests" / "fixtures" / "course_ok" / "content"
PAPER = "test-paper"
DPI = 130

PAGE1 = """Widget Sorting: A Synthetic Benchmark

Abstract. This entirely fictional paper exists so that an offline learning
engine can be tested without touching any real publication. We describe a
toy conveyor system that sorts widgets by colour and weight.

1. Introduction

Sorting widgets by hand is slow. In our imaginary factory the conveyor
operates at constant speed, and a camera classifies each widget as it
passes. After adding the classifier, sorting accuracy improved by 42
percent compared to the manual baseline.

2. Method

Each widget is photographed twice. The classifier outputs a confidence
score between zero and one. A widget is accepted when the score exceeds
the decision threshold; otherwise it falls through to the reject bin.
"""

PAGE2 = """3. Results

The system was evaluated on one thousand synthetic widgets. With a
threshold value of 0.75 the reject rate stayed below five percent while
accuracy remained high. Lowering the threshold increased throughput but
let misclassified widgets pass.

4. Conclusion

A fixed conveyor plus a thresholded classifier is enough to sort
imaginary widgets. No real data was harmed in the making of this paper.
"""

# Phrases m01.json anchors to. Regenerating must yield the same boxes.
HOTSPOT_PHRASES = {
    "p1-accuracy": (1, "sorting accuracy improved by 42"),
    "p1-conveyor": (1, "conveyor\noperates at constant speed"),
    "p2-threshold": (2, "threshold value of 0.75"),
}


def build_pdf(path: Path) -> fitz.Document:
    doc = fitz.open()
    for text in (PAGE1, PAGE2):
        page = doc.new_page(width=595, height=842)  # A4 portrait, points
        page.insert_textbox(fitz.Rect(56, 56, 539, 800), text, fontsize=11,
                            fontname="helv", lineheight=1.45)
    doc.save(path, deflate=True)
    return fitz.open(path)


def render_pages(doc: fitz.Document, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, page in enumerate(doc, start=1):
        pix = page.get_pixmap(dpi=DPI)
        pix.save(out_dir / f"p{i:02d}.png")


def resolve_hotspots(doc: fitz.Document) -> dict[str, list[float]]:
    boxes = {}
    for spot_id, (page_no, phrase) in HOTSPOT_PHRASES.items():
        page = doc[page_no - 1]
        rects = page.search_for(phrase.replace("\n", " "))
        if not rects:
            raise SystemExit(f"hotspot phrase not found: {spot_id}: {phrase!r}")
        union = rects[0]
        for r in rects[1:]:
            union |= r
        pr = page.rect
        boxes[spot_id] = [
            round(union.x0 / pr.width, 5),
            round(union.y0 / pr.height, 5),
            round(union.width / pr.width, 5),
            round(union.height / pr.height, 5),
        ]
    return boxes


def draw_figure(path: Path) -> None:
    """A deterministic little bar chart for the img block."""
    w, h = 480, 300
    img = Image.new("RGB", (w, h), "#1e1b2e")
    d = ImageDraw.Draw(img)
    bars = [("A", 120, "#f0a868"), ("B", 190, "#5fd0d6"), ("C", 90, "#a08cf0")]
    for i, (label, height, color) in enumerate(bars):
        x0 = 70 + i * 130
        d.rectangle([x0, h - 50 - height, x0 + 80, h - 50], fill=color)
        d.text((x0 + 34, h - 40), label, fill="#f1eef9")
    d.line([50, h - 50, w - 30, h - 50], fill="#7d7796", width=2)
    d.text((16, 12), "Widget throughput (synthetic)", fill="#b8b3cc")
    img.save(path)


def main() -> None:
    CONTENT.mkdir(parents=True, exist_ok=True)
    (CONTENT / "papers").mkdir(exist_ok=True)
    (CONTENT / "img").mkdir(exist_ok=True)

    pdf_path = CONTENT / "papers" / f"{PAPER}.pdf"
    doc = build_pdf(pdf_path)
    render_pages(doc, CONTENT / "img" / "papers" / PAPER)
    draw_figure(CONTENT / "img" / "fig-widget.png")

    sizes = {}
    for png in sorted((CONTENT / "img").rglob("*.png")):
        with Image.open(png) as im:
            sizes[str(png.relative_to(CONTENT))] = list(im.size)

    print("imgSizes:", json.dumps(sizes, indent=2))
    print("hotspot boxes:", json.dumps(resolve_hotspots(doc), indent=2))


if __name__ == "__main__":
    main()
