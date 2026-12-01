from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / ".github" / "skills" / "sigmasolve" / "examples" / "validation" / "run_validation.py"


def run_harness(*extra: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory(prefix="sigmasolve-validation-test-") as out:
        return subprocess.run(
            [sys.executable, str(HARNESS), "--out", out, *extra],
            capture_output=True,
            text=True,
            timeout=1800,
        )


class ValidationHarnessTests(unittest.TestCase):
    def test_gate_pipeline_runs_without_external_checkers(self) -> None:
        proc = run_harness("--no-checkers")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("VALIDATION PASSED", proc.stdout)
        self.assertIn("skip (checker unavailable)", proc.stdout)
        self.assertIn("UNVERIFIED", proc.stdout)

    @unittest.skipUnless(
        shutil.which("lean") and shutil.which("z3"),
        "needs lean and z3 on PATH (see examples/validation/README.md)",
    )
    def test_every_case_passes_with_real_checkers(self) -> None:
        proc = run_harness()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("VALIDATION PASSED", proc.stdout)
        self.assertNotIn("FAILED", proc.stdout)
        self.assertNotIn("skip (checker unavailable)", proc.stdout)
        for terminal in ("PROVED", "COUNTEREXAMPLE_FOUND", "UNVERIFIED"):
            self.assertIn(terminal, proc.stdout)


if __name__ == "__main__":
    unittest.main()
