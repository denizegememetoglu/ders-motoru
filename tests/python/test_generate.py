"""P4 gate: S2 generation against a scripted mock client — no network, ever.

The mock reuses the real client's make_request/with_feedback and only stubs
the HTTP call, so the exact bodies the real transport would send are what
gets validated here.
"""
import copy
import json
import shutil
from pathlib import Path

import pytest

from pipeline.generate.client import LLMResult, OpenAICompatibleClient, TokenBudget
from pipeline.generate.modules import generate_modules
from pipeline.generate.outline import ensure_outline
from pipeline.ingest.manifest import build_manifest

ROOT = Path(__file__).resolve().parents[2]
PDF = ROOT / "tests" / "fixtures" / "course_ok" / "content" / "papers" / "test-paper.pdf"
KNOWN_PHRASE = "threshold value of 0.75"  # really on page 2 of the fixture PDF


class MockClient(OpenAICompatibleClient):
    def __init__(self, script):
        super().__init__(base_url="http://mock.invalid", api_key="test", models={
            "cheap": "cheap-m", "balanced": "balanced-m", "max": "max-m"})
        self.script = script
        self.calls = []

    def call_json(self, body):
        self.calls.append(body)
        return LLMResult(payload=self.script(body), input_tokens=10, output_tokens=20)


def _section_of(body):
    system = body["messages"][0]["content"]
    for name in ("narrative", "walkthrough", "mechanical"):
        if f"## Section: {name}" in system:
            return name
    return "outline"


NARRATIVE = {"blocks": [
    {"type": "h", "text": "Eşik kavramı"},
    {"type": "text", "html": "<p>Gözlenen değer eşikle karşılaştırılır; ölçümün özü budur.</p>"},
]}
WALKTHROUGH = {"blocks": [
    {"type": "paperPage", "paper": "test-paper", "page": 2, "intro": "Şu satıra bak:",
     "hotspots": [{"id": "esik", "label": "Eşik", "search": KNOWN_PHRASE,
                   "explain": "Eşik cümlesi."}]},
    {"type": "code", "title": "Oranı yazdır", "starter": "# oran = ?\n",
     "solution": "oran = 3 / 4\nprint(oran)\n",
     "checks": [{"pattern": "oran", "msg": "oran adında değişken hesapla"}],
     "expectedOutput": "999"},  # a claim — must be stripped, runcode stamps the truth
]}
MECHANICAL = {"blocks": [
    {"type": "quiz", "q": "Eşik değeri kaç?", "choices": ["0.5", "0.75"], "answer": 1,
     "explain": "Kaynakta 0.75 geçiyor."},
    {"type": "hotspotHunt", "paper": "test-paper", "page": 2, "prompt": "Eşiğe tıkla",
     "answerId": "esik", "explain": "Bu cümle."},
    {"type": "checkpoint", "questions": [
        {"type": "quiz", "q": "Kontrol?", "choices": ["evet", "hayır"], "answer": 0,
         "explain": "Evet."}]},
]}
_SECTIONS = {"narrative": NARRATIVE, "walkthrough": WALKTHROUGH, "mechanical": MECHANICAL}


def happy_script(body):
    return copy.deepcopy(_SECTIONS[_section_of(body)])


OUTLINE = {"version": 1, "course": "kurs", "title": "Deneme", "approved": True, "modules": [
    {"id": "m01", "num": 1, "title": "Eşik", "learningObjectives": ["Eşiği açıkla"],
     "sourceIds": ["test-paper"], "estMinutes": 20, "needsHuman": False}]}


@pytest.fixture
def course(tmp_path):
    course_dir = tmp_path / "kurs"
    (course_dir / "sources").mkdir(parents=True)
    shutil.copy2(PDF, course_dir / "sources" / "test-paper.pdf")
    build_manifest(course_dir)
    return course_dir


def _module(course_dir, mid="m01"):
    return json.loads((course_dir / "modules" / f"{mid}.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- happy path

def test_generates_module_from_three_tiered_sections(course):
    client = MockClient(happy_script)
    report = generate_modules(course, OUTLINE, client=client, budget=TokenBudget(None))
    assert (report.written, report.skipped, report.needs_human) == (["m01"], [], [])

    module = _module(course)
    assert (module["id"], module["estMinutes"]) == ("m01", 20)
    assert "needsHuman" not in module
    types = [b["type"] for b in module["blocks"]]
    assert types == ["h", "text", "paperPage", "code", "quiz", "hotspotHunt", "checkpoint"]
    assert types[-1] == "checkpoint"  # the gate closes the module
    code = module["blocks"][3]
    assert "expectedOutput" not in code  # invented number did not survive
    # one call per section, routed to the right tier in order
    assert [c["model"] for c in client.calls] == ["max-m", "balanced-m", "cheap-m"]


def test_invalid_section_is_fed_back_and_retried(course):
    def flaky(body):
        payload = happy_script(body)
        if _section_of(body) == "mechanical" and len(body["messages"]) == 2:
            payload["blocks"][0]["answer"] = 9  # first attempt: out of range
        return payload

    client = MockClient(flaky)
    report = generate_modules(course, OUTLINE, client=client, budget=TokenBudget(None))
    mech = [c for c in client.calls if _section_of(c) == "mechanical"]
    assert len(mech) == 2
    retry_feedback = mech[1]["messages"][-1]["content"]
    assert "aralığı dışında" in retry_feedback  # the model was told exactly why
    assert report.needs_human == []
    assert _module(course)["blocks"][4]["answer"] == 1  # the corrected answer won


def test_section_degrades_to_stub_after_retries(course):
    def broken(body):
        payload = happy_script(body)
        if _section_of(body) == "mechanical":
            payload["blocks"][0]["answer"] = 9  # never fixed
        return payload

    client = MockClient(broken)
    report = generate_modules(course, OUTLINE, client=client, budget=TokenBudget(None))
    assert len([c for c in client.calls if _section_of(c) == "mechanical"]) == 3
    module = _module(course)
    assert module["needsHuman"] is True and module["stubSections"] == ["mechanical"]
    types = [b["type"] for b in module["blocks"]]
    assert types[:4] == ["h", "text", "paperPage", "code"]  # good sections survived
    assert types[-1] == "callout"  # the stub says a human must finish this
    assert report.needs_human == ["m01"]


def test_budget_stops_requests_before_they_are_sent(course):
    client = MockClient(happy_script)
    report = generate_modules(course, OUTLINE, client=client, budget=TokenBudget(1))
    assert client.calls == []  # the hard ceiling means zero requests, not smaller ones
    assert report.needs_human == ["m01"]
    assert len(report.budget["skipped"]) == 3
    assert _module(course)["stubSections"] == ["narrative", "walkthrough", "mechanical"]


# ---------------------------------------------------------------- reuse rules

def test_cache_makes_regeneration_free(course):
    first = MockClient(happy_script)
    generate_modules(course, OUTLINE, client=first, budget=TokenBudget(None))
    second = MockClient(happy_script)
    report = generate_modules(course, OUTLINE, client=second, budget=TokenBudget(None),
                              force=True)
    assert second.calls == []  # every section came from .ders-cache
    assert report.written == ["m01"]
    assert [b["type"] for b in _module(course)["blocks"]][-1] == "checkpoint"


def test_existing_module_file_is_never_overwritten(course):
    (course / "modules").mkdir()
    authored = {"id": "m01", "title": "Elle yazıldı", "estMinutes": 5, "blocks": []}
    (course / "modules" / "m01.json").write_text(
        json.dumps(authored, ensure_ascii=False), encoding="utf-8")
    client = MockClient(happy_script)
    report = generate_modules(course, OUTLINE, client=client, budget=TokenBudget(None))
    assert (report.written, report.skipped) == ([], ["m01"])
    assert client.calls == []  # skipped before any tokens were spent
    assert _module(course) == authored


def test_no_client_writes_a_single_needs_human_stub(course):
    report = generate_modules(course, OUTLINE, client=None, budget=TokenBudget(None))
    assert report.written == ["m01"] and report.needs_human == ["m01"]
    module = _module(course)
    assert module["needsHuman"] is True
    assert "DERS_LLM" in json.dumps(module)  # tells the user what to configure


# ---------------------------------------------------------------- S1 fallback

def test_outline_falls_back_to_heuristic_on_invalid_model_output(course):
    client = MockClient(lambda body: {"modules": "çorba"})
    result = ensure_outline(course, client=client, budget=TokenBudget(None))
    outline = result.outline
    assert outline["approved"] is False and outline["needsHuman"] is True
    assert outline["modules"]  # a deterministic draft, one module per source
    assert "deterministik taslak" in outline["notes"]
