import sys
from pathlib import Path

# store/, server/, cli/ are top-level packages in the repo (not installed —
# [tool.uv] package=false), so tests import them via the repo root.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
