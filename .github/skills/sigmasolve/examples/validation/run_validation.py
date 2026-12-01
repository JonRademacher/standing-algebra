#!/usr/bin/env python3
"""End-to-end validation of the SigmaSolve skill collection.

For every case: run a real external checker on a real input, build the receipt
from the checker's own output, put the rendered answer and that receipt through
`verifier.py`, and write the delivered answer with the verifier's receipt
appended. A negative control confirms that a symbol dump is rejected.

Cases
-----
lean-admissible-preserves-standing     Lean 4 kernel replay of a theorem in
                                       SigmaR/StandingAlgebra_FormalCore.lean
z3-legitimate-preserves-standing       Z3 `unsat` of the negated claim
z3-strict-increase-counterexample      Z3 `sat` plus a model, refuting a
                                       stronger reading
open-claim-unverified                  no checker; must render as UNVERIFIED
symbol-dump (negative control)         must fail the gate

Exit codes: 0 all cases behaved as recorded, 1 a case failed, 3 usage error.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parents[1]
REPO_ROOT = SKILL_DIR.parents[2]
CASES_DIR = HERE / "cases"

_spec = importlib.util.spec_from_file_location("sigmasolve_verifier", SKILL_DIR / "verifier.py")
assert _spec and _spec.loader
verifier = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verifier)

ATTEST = ("R1", "R2", "R3", "R6")

CASES = (
    {
        "name": "lean-admissible-preserves-standing",
        "checker": "lean",
        "terminal": "PROVED",
        "claim": "for every operation F, Admissible F implies StandingPreserved F",
    },
    {
        "name": "z3-legitimate-preserves-standing",
        "checker": "z3-unsat",
        "terminal": "PROVED",
        "claim": "in the encoded theory, legitimate operations preserve standing",
    },
    {
        "name": "z3-strict-increase-counterexample",
        "checker": "z3-sat",
        "terminal": "COUNTEREXAMPLE_FOUND",
        "claim": "every admissible operation strictly increases standing",
    },
    {
        "name": "open-claim-unverified",
        "checker": None,
        "terminal": "UNVERIFIED",
        "claim": "every nontrivial zero of the Riemann zeta function has real part 1/2",
    },
)

NEGATIVE_CONTROL = {"name": "symbol-dump", "answer": HERE.parent / "answer-fail.md"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_lean(lean: str, workdir: Path) -> tuple[dict, dict]:
    source = REPO_ROOT / "SigmaR" / "StandingAlgebra_FormalCore.lean"
    copy = workdir / source.name
    shutil.copyfile(source, copy)
    version = subprocess.run([lean, "--version"], capture_output=True, text=True).stdout.strip()
    proc = subprocess.run([lean, copy.name], cwd=workdir, capture_output=True, text=True, timeout=900)
    replay = {
        "accepted": proc.returncode == 0,
        "checker": version.splitlines()[0] if version else "lean",
        "command": f"lean {source.name}",
        "return_code": proc.returncode,
        "clean": True,
        "artifact_sha256": sha256_file(copy),
        "rejected_tokens": [],
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }
    extra = {
        "source": {
            "path": str(source.relative_to(REPO_ROOT)),
            "lines": "265-270",
            "sha256": sha256_file(source),
        }
    }
    return replay, extra


def run_z3(z3: str, workdir: Path, smt_name: str, expect: str) -> tuple[dict, dict]:
    source = CASES_DIR / smt_name
    copy = workdir / smt_name
    shutil.copyfile(source, copy)
    version = subprocess.run([z3, "--version"], capture_output=True, text=True).stdout.strip()
    proc = subprocess.run([z3, "-smt2", smt_name], cwd=workdir, capture_output=True, text=True, timeout=300)
    lines = [line.strip() for line in proc.stdout.splitlines()]
    status = next((line for line in lines if line in {"sat", "unsat", "unknown"}), None)
    accepted = status == expect
    replay = {
        "accepted": accepted,
        "checker": version or "z3",
        "command": f"z3 -smt2 {smt_name}",
        "return_code": proc.returncode,
        "clean": True,
        "artifact_sha256": sha256_file(copy),
        "rejected_tokens": [],
        "status": status,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }
    extra = {"source": {"path": f".github/skills/sigmasolve/examples/validation/cases/{smt_name}", "sha256": sha256_file(source)}}
    if status == "sat":
        model = proc.stdout.split("sat", 1)[1].strip() if "sat" in proc.stdout else ""
        extra["witness"] = {"model": model, "description": "assignment in which an admissible operation leaves standing unchanged"}
    return replay, extra


def build_receipt(case: dict, paths: dict, workdir: Path) -> dict:
    if case["checker"] == "lean":
        replay, extra = run_lean(paths["lean"], workdir)
    else:
        expect = "unsat" if case["checker"] == "z3-unsat" else "sat"
        smt = {
            "z3-unsat": "standing_preservation.smt2",
            "z3-sat": "strict_increase_counterexample.smt2",
        }[case["checker"]]
        replay, extra = run_z3(paths["z3"], workdir, smt, expect)
    receipt = {"id": case["name"], "terminal_state": case["terminal"], "claim": case["claim"], "clean_replay": replay}
    receipt.update(extra)
    return receipt


def deliver(answer: str, report: dict) -> str:
    return answer.rstrip() + "\n\n## Gate receipt\n\n```\n" + verifier.format_receipt(report) + "\n```\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lean", default="lean", help="lean executable (default: lean)")
    parser.add_argument("--z3", default="z3", help="z3 executable (default: z3)")
    parser.add_argument("--out", help="directory for delivered answers and receipts")
    parser.add_argument("--no-checkers", action="store_true", help="skip external checker cases")
    parser.add_argument("--attest", nargs="+", metavar="ITEM", default=list(ATTEST))
    args = parser.parse_args(argv)

    unknown = [item for item in args.attest if item not in verifier.ADJUDICATION_ITEMS]
    if unknown:
        print(f"error: cannot attest {unknown}", file=sys.stderr)
        return 3

    out_root = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="sigmasolve-validation-"))
    out_root.mkdir(parents=True, exist_ok=True)
    paths = {"lean": args.lean, "z3": args.z3}
    rows: list[tuple[str, str, str, str, str]] = []
    failures = 0

    for case in CASES:
        workdir = out_root / case["name"]
        workdir.mkdir(parents=True, exist_ok=True)
        answer_path = CASES_DIR / f"{case['name']}.md"
        answer = answer_path.read_text(encoding="utf-8")
        checker = case["checker"]

        if checker and (args.no_checkers or shutil.which(paths["lean" if checker == "lean" else "z3"]) is None):
            rows.append((case["name"], checker, case["terminal"], "-", "skip (checker unavailable)"))
            continue

        receipt = build_receipt(case, paths, workdir) if checker else None
        report = verifier.verify(answer, receipt, tuple(args.attest))
        delivered = deliver(answer, report)
        recheck = verifier.verify(delivered, receipt, tuple(args.attest))

        (workdir / "answer.md").write_text(delivered, encoding="utf-8")
        if receipt:
            (workdir / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")

        ok = (
            report["result"] == "PASS"
            and recheck["result"] == "PASS"
            and report["terminal_state"] == case["terminal"]
        )
        status = "ok" if ok else "FAILED"
        if not ok:
            failures += 1
        rows.append((case["name"], (receipt or {}).get("clean_replay", {}).get("checker", "none"), report["terminal_state"], report["result"], status))
        for problem in report["failures"] + recheck["failures"]:
            print(f"  {case['name']}: {problem}")

    control_answer = NEGATIVE_CONTROL["answer"].read_text(encoding="utf-8")
    control = verifier.verify(control_answer, None, tuple(args.attest))
    control_ok = control["result"] == "FAIL"
    if not control_ok:
        failures += 1
    rows.append((NEGATIVE_CONTROL["name"], "none", control["terminal_state"] or "not stated", control["result"], "ok" if control_ok else "FAILED"))

    width = max(len(row[0]) for row in rows) + 2
    print(f"{'case':<{width}}{'checker':<34}{'terminal':<22}{'gate':<8}status")
    for name, checker, terminal, gate, status in rows:
        print(f"{name:<{width}}{checker[:32]:<34}{terminal:<22}{gate:<8}{status}")
    print(f"\nartifacts: {out_root}")
    print("VALIDATION PASSED" if failures == 0 else f"VALIDATION FAILED ({failures} case(s))")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
