"""S0→S5 against the real synthetic PDF: ingest, resolve, charts, build."""
import json
import shutil
from pathlib import Path

import pytest

from pipeline.build import build_course
from pipeline.ingest.manifest import build_manifest
from pipeline.resolve.charts import resolve_charts
from pipeline.resolve.hotspots import PaperResolver

ROOT = Path(__file__).resolve().parents[2]
PDF = ROOT / "tests" / "fixtures" / "course_ok" / "content" / "papers" / "test-paper.pdf"
# The committed fixture's hand-checked answer for this exact phrase (page 2).
KNOWN_PHRASE = "threshold value of 0.75"
KNOWN_BOX = [0.09412, 0.1276, 0.18704, 0.01795]


@pytest.fixture
def course(tmp_path):
    course_dir = tmp_path / "kurs"
    (course_dir / "sources").mkdir(parents=True)
    shutil.copy2(PDF, course_dir / "sources" / "test-paper.pdf")
    (course_dir / "course.json").write_text(json.dumps({
        "id": "kurs", "title": "Deneme Kursu", "subtitle": "", "icon": "📘",
        "deadline": None}), encoding="utf-8")
    return course_dir


def _write_module(course_dir, module):
    (course_dir / "modules").mkdir(exist_ok=True)
    (course_dir / "modules" / f"{module['id']}.json").write_text(
        json.dumps(module, ensure_ascii=False), encoding="utf-8")


GOOD_MODULE = {
    "id": "m01", "num": 1, "title": "Deneme modülü", "estMinutes": 5,
    "blocks": [
        {"type": "h", "text": "Başlık"},
        {"type": "paperPage", "paper": "test-paper", "page": 2, "intro": "Bak:",
         "hotspots": [{"id": "esik", "label": "Eşik", "search": KNOWN_PHRASE,
                       "explain": "Eşik cümlesi."}]},
        {"type": "hotspotHunt", "paper": "test-paper", "page": 2,
         "prompt": "Eşiğin geçtiği cümleye tıkla", "answerId": "esik",
         "explain": "Bu cümle."},
        {"type": "quiz", "q": "Kaç sayfa?", "choices": ["Bir", "İki"], "answer": 1,
         "explain": "İki sayfa."},
        {"type": "code", "title": "Oranı yazdır", "starter": "# oran = ?\n",
         "solution": "oran = 3 / 4\nprint(f'oran = {oran}')\n",
         "checks": [{"pattern": "oran", "msg": "oran adında değişken hesapla"}]},
    ],
}


# ---------------------------------------------------------------- ingest

def test_ingest_pdf_produces_pages_text_and_stable_manifest(course):
    manifest = build_manifest(course)
    (record,) = manifest["sources"]
    assert (record["kind"], record["pages"]) == ("pdf", 2)
    assert "42" in record["textPreview"]  # real text off page 1
    for n in (1, 2):
        assert (course / "content" / "img" / "papers" / "test-paper" / f"p{n:02d}.png").is_file()
    extracted = json.loads((course / record["extracted"]).read_text(encoding="utf-8"))
    assert len(extracted["pages"]) == 2 and "0.75" in extracted["pages"][1]
    # unchanged source → identical manifest on re-run (extraction skipped)
    assert build_manifest(course) == manifest


def test_ingest_skips_unsupported_files(course):
    (course / "sources" / "ses.ogg").write_bytes(b"\x00\x01")
    manifest = build_manifest(course)
    assert manifest["skipped"] == ["ses.ogg"]
    assert [r["id"] for r in manifest["sources"]] == ["test-paper"]


# ---------------------------------------------------------------- resolve

def test_resolver_finds_the_known_phrase(course):
    with PaperResolver(course / "sources") as resolver:
        box, status = resolver.resolve("test-paper", 2, KNOWN_PHRASE)
        assert status == "ok"
        assert box == pytest.approx(KNOWN_BOX, abs=1e-3)
        # whitespace-normalised retry
        box2, _ = resolver.resolve("test-paper", 2, "threshold  value  of  0.75")
        assert box2 == pytest.approx(box, abs=1e-5)
        assert resolver.resolve("test-paper", 2, "boyle bir metin kesinlikle yok") == (None, "MISS")
        assert resolver.resolve("test-paper", 9, "x")[1] == "sayfa aralığı dışında"


def test_chart_renders_from_real_xlsx_data(course):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["grup", "deger"])
    for row in (("a", 1), ("a", 3), ("b", 5)):
        ws.append(row)
    wb.save(course / "sources" / "veri.xlsx")
    build_manifest(course)

    module = {"id": "m01", "blocks": [{
        "type": "img", "alt": "Ortalama değerler",
        "chartSpec": {"source": "veri", "kind": "bar", "x": "grup", "y": "deger",
                      "agg": "mean", "title": "Deneme"}}]}
    issues = []
    resolve_charts(module, course, issues)
    assert issues == []
    src = module["blocks"][0]["src"]
    assert src.startswith("img/charts/") and (course / "content" / src).is_file()


# ---------------------------------------------------------------- build

def test_build_resolves_runs_and_writes_content(course):
    _write_module(course, GOOD_MODULE)
    result = build_course(course, prefer_runner="python")
    assert result.built, [str(i) for i in result.issues]

    built = json.loads((course / "content" / "m01.json").read_text(encoding="utf-8"))
    paper_block = built["blocks"][1]
    assert paper_block["hotspots"][0]["box"] == pytest.approx(KNOWN_BOX, abs=1e-3)
    assert built["blocks"][2]["_target"] == paper_block["hotspots"][0]["box"]
    assert built["blocks"][4]["expectedOutput"] == "oran = 0.75"  # real run, not a claim

    manifest = json.loads((course / "content" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["course"]["title"] == "Deneme Kursu"
    assert manifest["modules"] == ["m01.json"]
    assert manifest["built"] is True and manifest["buildStamp"].startswith("sha-")
    assert manifest["imgSizes"]["img/papers/test-paper/p01.png"][0] > 0
    assert (course / "content" / "papers" / "test-paper.pdf").is_file()


def test_build_refuses_a_broken_module(course):
    bad = json.loads(json.dumps(GOOD_MODULE))
    bad["blocks"][3]["answer"] = 9  # out of range
    _write_module(course, bad)
    result = build_course(course, prefer_runner="python")
    assert not result.built
    assert not (course / "content" / "manifest.json").exists()  # content untouched
