"""S4 execution check: run every code block's solution for real and stamp
the captured stdout into expectedOutput — the degrade text the student sees
must be what the code actually prints, never what a model claims it prints.

Preferred engine: node + the vendored Pyodide (identical to the browser).
Fallback: `python3 -I` with a loud warning — fine for pure-Python solutions,
but package-using courses need node.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from ..common import Issue

RUNNER_MJS = Path(__file__).with_name("runner.mjs")
JOB_TIMEOUT = 120  # first pyodide job includes interpreter boot


class CodeRunner:
    """One runner per course. engine == 'node' or 'python'."""

    def __init__(self, vendor_dir: Path, prefer: str = "node"):
        self.vendor_dir = Path(vendor_dir)
        self._proc: subprocess.Popen | None = None
        self.engine = "python"
        if prefer == "node" and shutil.which("node") and (self.vendor_dir / "pyodide.mjs").is_file():
            self.engine = "node"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self) -> None:
        if self._proc:
            self._proc.stdin.close()
            self._proc.wait(timeout=10)
            self._proc = None

    def _node(self) -> subprocess.Popen:
        if self._proc is None:
            self._proc = subprocess.Popen(
                ["node", str(RUNNER_MJS), str(self.vendor_dir)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True)
            ready = json.loads(self._proc.stdout.readline())
            if not ready.get("ready"):
                raise RuntimeError(f"pyodide runner başlayamadı: {ready}")
        return self._proc

    def run(self, code: str, packages: list[str] | None = None,
            files: list[dict] | None = None) -> tuple[bool, str, str]:
        """Returns (ok, output, error)."""
        if self.engine == "node":
            proc = self._node()
            proc.stdin.write(json.dumps({
                "id": "job", "code": code, "packages": packages or [],
                "files": files or []}) + "\n")
            proc.stdin.flush()
            result = json.loads(proc.stdout.readline())
            return bool(result.get("ok")), result.get("output", ""), result.get("error", "")
        return self._python(code)

    @staticmethod
    def _python(code: str) -> tuple[bool, str, str]:
        try:
            result = subprocess.run(
                [sys.executable, "-I", "-"], input=code, capture_output=True,
                text=True, timeout=JOB_TIMEOUT)
        except subprocess.TimeoutExpired:
            return False, "", f"zaman aşımı ({JOB_TIMEOUT}s)"
        output = result.stdout.rstrip("\n")
        if result.returncode != 0:
            return False, output, result.stderr.strip().splitlines()[-1] if result.stderr else "hata"
        return True, output, ""


def fill_expected_outputs(module: dict, runner: CodeRunner, course_dir: Path,
                          pyodide_cfg: dict, issues: list[Issue]) -> None:
    """Mutates code blocks: expectedOutput := the real run's stdout."""
    name = module.get("id", "?")
    packages = list(pyodide_cfg.get("packages") or [])
    files = [{"path": str(course_dir / "content" / f.get("url", "")),
              "mountAs": f.get("mountAs") or Path(f.get("url", "")).name}
             for f in pyodide_cfg.get("files") or []]
    warned_python = False
    for i, block in enumerate(module.get("blocks", [])):
        if not isinstance(block, dict) or block.get("type") != "code":
            continue
        where = f"{name} #{i} (code)"
        if runner.engine == "python" and not warned_python:
            issues.append(Issue("warn", where,
                                "node/pyodide yok — python3 -I ile çalıştırıldı; paket "
                                "kullanan kurslarda çıktı birebir olmayabilir"))
            warned_python = True
        ok, output, error = runner.run(str(block.get("solution", "")), packages, files)
        if not ok:
            issues.append(Issue("error", where, f"solution çalışmıyor: {error}"))
            continue
        previous = block.get("expectedOutput")
        if previous is not None and str(previous) != output:
            issues.append(Issue("warn", where,
                                "expectedOutput gerçek çıktıyla değiştirildi (uydurma sayı koruması)"))
        block["expectedOutput"] = output
