"""P3 gate: `ders doctor` must catch EVERY seeded defect in course_broken,
must stay read-only, and must stay quiet on the healthy fixture."""
import hashlib
from pathlib import Path

from cli import ders

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"

# One marker per seeded defect — all ten, by design of the fixture.
DEFECT_MARKERS = [
    "quiz answer aralığı dışında",     # bad answer key
    "hotspot çözülemedi",              # unresolvable search string
    "starter ile solution aynı",       # no actual task
    "solution kendi check'ini geçmiyor",  # model answer fails its own gate
    "görsel yok",                      # missing asset
    "estMinutes yok",                  # live plan cannot invent minutes
    "regex bozuk",                     # non-compiling check pattern
    "TÜRKÇE HARF EKSİK",               # ASCII-typed Turkish drift
    "fill accept boş",                 # nothing would ever be accepted
    "match çiftinde left/right yok",   # incomplete pair
]


def _tree_digest(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file():
            h.update(str(path.relative_to(root)).encode())
            h.update(path.read_bytes())
    return h.hexdigest()


def test_doctor_catches_all_ten_seeded_defects(capsys):
    before = _tree_digest(FIXTURES / "course_broken")
    rc = ders.main(["doctor", "course_broken", "--courses-dir", str(FIXTURES)])
    out = capsys.readouterr().out
    assert rc == 1, out
    missing = [m for m in DEFECT_MARKERS if m not in out]
    assert not missing, f"doctor şu defektleri kaçırdı: {missing}\n---\n{out}"
    # doctor promises to write nothing — the fixture must be byte-identical
    assert _tree_digest(FIXTURES / "course_broken") == before


def test_doctor_reports_zero_errors_on_the_good_fixture(capsys):
    rc = ders.main(["doctor", "course_ok", "--courses-dir", str(FIXTURES)])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "özet: 0 hata" in out
