"""S4 static checks: every defect class the prototype actually shipped is an
error here, so `ders doctor` catches it before a student ever sees it.

Checks that need execution (does the solution really print expectedOutput?)
live in runcode.py; everything knowable from the JSON alone lives here.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..common import Issue

# The engine's 19 renderers (blocks/index.js RENDERERS) and the fields each
# one reads unconditionally. An unknown type renders as a warning callout in
# the engine — at build time it is an error.
REQUIRED = {
    "text": ["html"], "h": ["text"], "callout": ["html"], "formula": ["tex"],
    "table": ["headers", "rows"], "steps": ["items"], "img": ["src"],
    "paperPage": ["paper", "page", "hotspots"],
    "hotspotHunt": ["paper", "page", "prompt"],
    "quiz": ["q", "choices", "answer"], "multi": ["q", "choices", "answers"],
    "fill": ["prompt", "accept"], "match": ["pairs"], "order": ["items"],
    "flashcard": ["front", "back"], "sayIt": ["tr", "en", "keywords"],
    "code": ["starter", "solution"], "checkpoint": ["questions"], "boss": ["questions"],
}
GRADED = {"quiz", "multi", "fill", "match", "order", "sayIt", "code", "hotspotHunt"}

# Keys whose values are legitimately non-Turkish (English source quotes,
# code, regexes, identifiers) — excluded from the diacritic-drift scan.
SKIP_KEYS = {
    "en", "keywords", "accept", "search", "tex", "pattern", "starter",
    "solution", "expectedOutput", "src", "paper", "id", "answerId", "type",
    "variant", "icon", "chartSpec", "label",
}
_LETTERS = re.compile(r"[A-Za-zçğıöşüÇĞİÖŞÜ]")
_DIACRITICS = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
MIN_SCAN_LETTERS = 300  # short blocks: ratio too noisy to judge
MIN_DIA_PCT = 3         # healthy Turkish prose measures 7–11%
MIN_ASCII_TR_HITS = 2   # ratio alone also fires on English/unit-table blocks

# ASCII spellings of common Turkish words that normally carry diacritics.
# A low diacritic ratio by itself is not proof of drift: quote banks written
# in English on purpose and symbol/unit-heavy tables measure near 0% too.
# Drift is only reported when the text also CONTAINS Turkish typed without
# its letters — these tokens don't occur in genuine English or math prose.
_ASCII_TURKISH = re.compile(
    r"\b(?:icin|cunku|degil|soyle|boyle|nasil|buyuk|kucuk|dusuk|yuksek|"
    r"gecis\w*|olcum\w*|olcul\w*|cozelti\w*|cozunme\w*|cozum\w*|yuzey\w*|"
    r"uzeri\w*|ustun\w*|dogru\w*|yanlis\w*|gorul\w*|gorun\w*|dusun\w*|"
    # bare "sonuc" only: suffixed forms (sonucu, sonuca) soften ç→c and are
    # correct Turkish without any diacritic in the word
    r"dusus\w*|dusuy\w*|sicaklik\w*|degisken\w*|deger\w*|sonuc|"
    r"surec\w*|ornek\w*|ogren\w*|kosul\w*|olcek\w*|yontem\w*|acikla\w*|"
    r"onemli|gunes|isik|suphe\w*|baglan\w*|gozlenen|egilim)\b")

# IGNORECASE would be wrong here: Python folds ASCII "i" against dotless
# "ı", so properly-written "nasıl" would match the drift token "nasil".
# Instead the scanned text is lowercased Turkish-style before matching.
_TR_FOLD = str.maketrans({"I": "ı", "İ": "i"})


def _turkish_strings(node, out: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key not in SKIP_KEYS:
                _turkish_strings(value, out)
    elif isinstance(node, list):
        for value in node:
            _turkish_strings(value, out)
    elif isinstance(node, str):
        out.append(node)


def _dia_drift(block: dict) -> bool:
    """True if the block reads like Turkish typed without Turkish letters
    ("icin", "degil") — the prototype's worst content corruption."""
    segments: list[str] = []
    _turkish_strings(block, segments)
    text = " ".join(segments)
    letters = len(_LETTERS.findall(text))
    if letters <= MIN_SCAN_LETTERS:
        return False
    if 100 * len(_DIACRITICS.findall(text)) / letters >= MIN_DIA_PCT:
        return False
    folded = text.translate(_TR_FOLD).lower()
    return len(_ASCII_TURKISH.findall(folded)) >= MIN_ASCII_TR_HITS


def _check_code(block: dict, where: str, issues: list[Issue]) -> None:
    starter = str(block.get("starter", ""))
    solution = str(block.get("solution", ""))
    if starter.strip() == solution.strip():
        issues.append(Issue("error", where, "starter ile solution aynı — görev diye bir şey kalmıyor"))
    for ci, check in enumerate(block.get("checks", [])):
        pattern = str(check.get("pattern", ""))
        try:
            compiled = re.compile(pattern, re.M)
        except re.error as err:
            issues.append(Issue("error", where, f"check #{ci} regex bozuk {pattern!r} ({err})"))
            continue
        # The engine tests checks against the SOURCE the student typed —
        # so the model answer must pass its own checks, statically.
        if solution and not compiled.search(solution):
            issues.append(Issue("error", where,
                                f"solution kendi check'ini geçmiyor: {pattern!r}"))


def _check_block(block, where: str, course_dir: Path, issues: list[Issue]) -> None:
    if not isinstance(block, dict):
        issues.append(Issue("error", where, f"blok bir nesne değil ({type(block).__name__})"))
        return
    btype = block.get("type")
    if btype not in REQUIRED:
        issues.append(Issue("error", where, f"bilinmeyen blok tipi {btype!r}"))
        return
    required = REQUIRED[btype]
    if btype == "img" and block.get("chartSpec"):
        required = []  # src is produced by the chart renderer at build time
    for field in required:
        if field not in block:
            issues.append(Issue("error", where, f"{btype} bloğunda {field!r} alanı yok"))
            return

    if btype == "quiz":
        choices = block["choices"]
        if len(choices) < 2:
            issues.append(Issue("error", where, "quiz seçenek sayısı < 2"))
        answer = block["answer"]
        if not isinstance(answer, int) or not 0 <= answer < len(choices):
            issues.append(Issue("error", where,
                                f"quiz answer aralığı dışında ({answer}/{len(choices)})"))
    elif btype == "multi":
        if not block["answers"]:
            issues.append(Issue("error", where, "multi answers boş"))
        for a in block["answers"]:
            if not isinstance(a, int) or not 0 <= a < len(block["choices"]):
                issues.append(Issue("error", where, f"multi answers aralığı dışında ({a})"))
    elif btype == "fill":
        if not block["accept"]:
            issues.append(Issue("error", where, "fill accept boş — hiçbir cevap doğru sayılmaz"))
    elif btype == "match":
        for p in block["pairs"]:
            if not isinstance(p, dict) or "left" not in p or "right" not in p:
                issues.append(Issue("error", where, "match çiftinde left/right yok"))
    elif btype == "order":
        if len(block["items"]) < 3:
            issues.append(Issue("warn", where, "order 3 maddeden az"))
    elif btype == "sayIt":
        if not block["keywords"]:
            issues.append(Issue("error", where, "sayIt keywords boş"))
    elif btype == "code":
        _check_code(block, where, issues)
    elif btype == "img":
        src = block.get("src")
        if src and not (course_dir / "content" / src).is_file():
            issues.append(Issue("error", where, f"görsel yok -> {src}"))
    elif btype in ("paperPage", "hotspotHunt"):
        stem, page = str(block["paper"]), int(block.get("page", 0))
        png = course_dir / "content" / "img" / "papers" / stem / f"p{page:02d}.png"
        pdf = course_dir / "sources" / f"{stem}.pdf"
        if not png.is_file() and not pdf.is_file():
            issues.append(Issue("error", where,
                                f"sayfa görseli de kaynak PDF de yok ({stem} s.{page})"))
    elif btype == "boss":
        for qi, q in enumerate(block["questions"]):
            if not isinstance(q, dict) or not q.get("keywords"):
                issues.append(Issue("error", f"{where} soru {qi}", "boss keywords boş"))
            elif int(q.get("minKeywords", 1)) > len(q["keywords"]):
                issues.append(Issue("error", f"{where} soru {qi}",
                                    "minKeywords keyword sayısından büyük — geçilemez"))


def validate_module(module: dict, course_dir: Path) -> list[Issue]:
    issues: list[Issue] = []
    name = module.get("id", "?")
    for key in ("id", "title", "blocks"):
        if key not in module:
            issues.append(Issue("error", name, f"kök nesnede {key!r} yok"))
    minutes = module.get("estMinutes")
    if not isinstance(minutes, int) or minutes <= 0:
        issues.append(Issue("error", name,
                            "estMinutes yok — canlı plan bu sayıyı uyduramaz"))

    graded = checkpoints = 0
    for i, block in enumerate(module.get("blocks", [])):
        btype = block.get("type") if isinstance(block, dict) else None
        where = f"{name} #{i} ({btype})"
        _check_block(block, where, course_dir, issues)
        if btype in GRADED:
            graded += 1
        if btype == "checkpoint":
            checkpoints += 1
            for qi, q in enumerate(block.get("questions", [])):
                _check_block(q, f"{name} #{i}.cp{qi} "
                             f"({q.get('type') if isinstance(q, dict) else '?'})",
                             course_dir, issues)
        if isinstance(block, dict) and _dia_drift(block):
            issues.append(Issue("error", where,
                                "TÜRKÇE HARF EKSİK — blok ASCII yazılmış (icin/degil drift)"))

    if checkpoints != 1:
        issues.append(Issue("warn", name, f"checkpoint sayısı {checkpoints} (1 olmalı)"))
    if graded < 3:
        issues.append(Issue("warn", name, f"sadece {graded} puanlı görev var"))
    return issues
