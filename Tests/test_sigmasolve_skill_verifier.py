from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".github" / "skills" / "sigmasolve"
EXAMPLES = SKILL_DIR / "examples"

_spec = importlib.util.spec_from_file_location("sigmasolve_verifier", SKILL_DIR / "verifier.py")
assert _spec and _spec.loader
verifier = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verifier)

ATTEST = ("R1", "R2", "R3", "R6")


def read(name: str) -> str:
    return (EXAMPLES / name).read_text(encoding="utf-8")


class GateVerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pass_answer = read("answer-pass.md")
        self.fail_answer = read("answer-fail.md")
        self.pass_receipt = json.loads(read("receipt-pass.json"))
        self.fail_receipt = json.loads(read("receipt-fail.json"))

    # 1: the shipped examples behave as documented

    def test_pass_example_passes_only_with_attestation(self) -> None:
        report = verifier.verify(self.pass_answer, self.pass_receipt, ATTEST)
        self.assertEqual(report["result"], "PASS", report["failures"])
        self.assertEqual(report["v_gate"], "pass")
        self.assertEqual(report["r_gate"], "pass")
        self.assertEqual(report["terminal_state"], "PROVED")

    def test_pass_example_is_review_without_attestation(self) -> None:
        report = verifier.verify(self.pass_answer, self.pass_receipt)
        self.assertEqual(report["result"], "REVIEW")
        self.assertEqual(sorted(report["adjudication_required"]), sorted(ATTEST))

    def test_symbol_dump_fails(self) -> None:
        report = verifier.verify(self.fail_answer, None, ATTEST)
        self.assertEqual(report["result"], "FAIL")
        for item in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"):
            self.assertEqual(report["items"][item], "fail", item)

    def test_attestation_cannot_override_a_machine_failure(self) -> None:
        report = verifier.verify(self.fail_answer, None, ATTEST)
        self.assertEqual(report["items"]["R5"], "fail")
        self.assertEqual(report["result"], "FAIL")

    # 2: V-GATE status integrity

    def test_proved_requires_a_clean_replay(self) -> None:
        report = verifier.verify(self.pass_answer, self.fail_receipt, ATTEST)
        self.assertEqual(report["result"], "FAIL")
        self.assertEqual(report["v_gate"], "fail")
        joined = " ".join(report["failures"])
        for fragment in ("accepted = true", "return_code = 0", "replay command", "artifact_sha256"):
            self.assertIn(fragment, joined)

    def test_proved_without_any_replay_record_fails(self) -> None:
        report = verifier.verify(self.pass_answer, {"terminal_state": "PROVED"}, ATTEST)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("clean_replay record" in f for f in report["failures"]))

    def test_unapproved_terminal_state_fails(self) -> None:
        report = verifier.verify(self.pass_answer, {"terminal_state": "PROBABLY_TRUE"}, ATTEST)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("not one of the approved states" in f for f in report["failures"]))

    def test_unverified_with_an_accepted_replay_fails(self) -> None:
        receipt = dict(self.pass_receipt, terminal_state="UNVERIFIED")
        answer = self.pass_answer.replace("Terminal state: PROVED", "Terminal state: UNVERIFIED")
        answer = answer.replace("terminal_state: PROVED", "terminal_state: UNVERIFIED")
        report = verifier.verify(answer, receipt, ATTEST)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("contradicts an accepted replay" in f for f in report["failures"]))

    def test_proved_with_not_run_reproduce_block_fails(self) -> None:
        answer = self.pass_answer.replace(
            "reproduce: lake env lean Main.lean", "reproduce: not run \u2014 unverified"
        )
        report = verifier.verify(answer, self.pass_receipt, ATTEST)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("not run" in f and "contradicts" in f for f in report["failures"]))

    def test_forbidden_escape_in_a_fenced_block_fails(self) -> None:
        answer = self.pass_answer + "\n```lean\ntheorem cheat : 1 = 2 := by sorry\n```\n"
        report = verifier.verify(answer, self.pass_receipt, ATTEST)
        self.assertEqual(report["result"], "FAIL")
        self.assertTrue(any("forbidden escape 'sorry'" in f for f in report["failures"]))

    # 3: R-GATE machine subset

    def test_banned_phrase_needs_a_named_bridge(self) -> None:
        bare = "1. Clearly the equation holds."
        bridged = "1. `[def]` Clearly the equation holds by the definition of addition."
        self.assertTrue(verifier.check_r5(bare))
        self.assertEqual(verifier.check_r5(bridged), [])

    def test_banned_phrase_inside_a_code_span_is_ignored(self) -> None:
        self.assertEqual(verifier.check_r5("The word `clearly` is banned here."), [])

    def test_each_step_needs_exactly_one_tag(self) -> None:
        untagged = "1. Add zero to both sides.\n2. `[def]` Addition returns n.\n"
        two_tags = "1. `[def]` `[verifier: lean, ok]` Addition returns n.\n"
        clean = "1. `[def]` Addition on n returns n.\n2. `[verifier: lean, ok]` Accepted.\n"
        self.assertTrue(verifier.check_r3(untagged))
        self.assertTrue(any("2 tags" in problem for problem in verifier.check_r3(two_tags)))
        self.assertEqual(verifier.check_r3(clean), [])

    def test_summary_must_precede_the_first_display_equation(self) -> None:
        bad = "$$ x = y $$\n\nThis note is short. It has words.\n\nReader: anyone.\n"
        self.assertTrue(any("summary" in p for p in verifier.check_r8(bad)))

    def test_overclaim_is_flagged_unless_negated(self) -> None:
        self.assertTrue(verifier.check_r9("This is a novel result.", "UNRESOLVED"))
        self.assertEqual(verifier.check_r9("This is not a novel result.", "UNRESOLVED"), [])

    def test_verification_note_required_when_a_checker_is_cited(self) -> None:
        text = "3. `[verifier: lean, ok]` Accepted.\n"
        self.assertTrue(any("verification is not validation" in p for p in verifier.check_r9(text, None)))

    # 4: CLI contract

    def test_cli_exit_codes(self) -> None:
        script = str(SKILL_DIR / "verifier.py")
        base = [sys.executable, script, str(EXAMPLES / "answer-pass.md")]

        passed = subprocess.run(
            base + ["--receipt", str(EXAMPLES / "receipt-pass.json"), "--attest", *ATTEST],
            capture_output=True,
            text=True,
        )
        self.assertEqual(passed.returncode, 0, passed.stdout + passed.stderr)
        self.assertIn("SIGMASOLVE: PASS", passed.stdout)

        review = subprocess.run(base + ["--receipt", str(EXAMPLES / "receipt-pass.json")], capture_output=True, text=True)
        self.assertEqual(review.returncode, 2, review.stdout + review.stderr)

        failed = subprocess.run([sys.executable, script, str(EXAMPLES / "answer-fail.md")], capture_output=True, text=True)
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)

        machine = subprocess.run(
            base + ["--receipt", str(EXAMPLES / "receipt-pass.json"), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(json.loads(machine.stdout)["result"], "REVIEW")


if __name__ == "__main__":
    unittest.main()
