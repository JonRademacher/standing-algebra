#!/usr/bin/env python3
"""SigmaSolve gate verifier: V-GATE status integrity plus the machine-checkable
part of R-GATE.

Portable and standard-library only, so any host that can run Python 3 can check
a delivered answer and its receipt before the answer is presented as settled.

What it checks
--------------
V-GATE (status integrity), from the receipt JSON:
  * the terminal state is one of the approved names in SKILL.md section 6;
  * ``PROVED`` and ``DISPROVED`` carry a clean replay: a named checker, the exact
    command, return code 0, and an artifact hash;
  * ``COUNTEREXAMPLE_FOUND`` carries a witness;
  * ``UNVERIFIED`` does not carry an accepted replay;
  * no forbidden escape token (``sorry``, ``admit``, ``axiom``, ``unsafe``) in a
    fenced Lean/Coq/SMT block of the answer.

R-GATE (readable rendering), from the answer text:
  * R1 quantifier or domain phrase present;
  * R2 a definitions section or at least one ``[def]`` step;
  * R3 numbered steps, each with exactly one justification tag;
  * R4 one declared terminal state plus a verified/assumed/computed/
    conjectured/open breakdown;
  * R5 no banned phrase without a named bridge in the same sentence;
  * R6 falsifier and scope both stated;
  * R7 a reproduce block or the exact string ``not run — unverified``;
  * R8 reader level declared and a plain summary before the first display
    equation;
  * R9 no overclaim, and the verification-is-not-validation note where a
    checker was actually cited.

Fail-closed by design
---------------------
The machine cannot judge the substance of R1, R2, R3, or R6. A structurally
clean answer therefore reports ``REVIEW``, not ``PASS``, until the caller
attests those items with ``--attest``. Attestation never overrides a machine
failure: a failed item stays failed.

Exit codes
----------
0 PASS, 1 FAIL, 2 REVIEW (not yet a pass), 3 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TERMINAL_STATES = (
    "PROVED",
    "DISPROVED",
    "COUNTEREXAMPLE_FOUND",
    "FORMALIZATION_UNRESOLVED",
    "PREMISE_MISSING",
    "REPRESENTATION_MISMATCH",
    "VERIFIER_UNAVAILABLE",
    "VERIFIER_TIMEOUT",
    "SEARCH_BUDGET_EXHAUSTED",
    "PARTIAL_LEMMAS_VERIFIED",
    "UNRESOLVED",
    "UNVERIFIED",
)

REPLAY_REQUIRED = frozenset({"PROVED", "DISPROVED"})

BANNED_PHRASES = (
    "clearly",
    "obviously",
    "trivially",
    "it follows",
    "standard",
    "one can show",
)

STEP_TAG_RE = re.compile(
    r"\[(?:def|assumption|computation|citation:[^\]]*|verifier:[^\]]*|conjecture)\]"
)

BRIDGE_RE = re.compile(
    r"\[(?:def|assumption|computation|citation:[^\]]*|verifier:[^\]]*|conjecture)\]"
    r"|\bby (?:the )?(?:definition|lemma|theorem|proposition|corollary|axiom|construction)\b",
    re.IGNORECASE,
)

STEP_START_RE = re.compile(r"^\s*(?:>\s*)?(?:[-*+]\s+)?\d{1,2}[.)]\s+", re.MULTILINE)

DECLARED_STATE_RE = re.compile(
    r"terminal[_ ]state\s*\**\s*[:=]\s*\**\s*([A-Z_]{4,})", re.IGNORECASE
)

REPRODUCE_RE = re.compile(r"^\s*\**\s*reproduce\s*\**\s*[:=]\s*(.+)$", re.IGNORECASE | re.MULTILINE)

NOT_RUN_RE = re.compile(r"not\s+run\s*[\u2014\u2013-]\s*unverified", re.IGNORECASE)

READER_RE = re.compile(r"^\s*(?:[-*+]\s*)?\**\s*reader(?:\s+contract)?\b", re.IGNORECASE | re.MULTILINE)

DISPLAY_MATH_RE = re.compile(r"^\s*(?:\$\$|\\\[|\\begin\{)", re.MULTILINE)

QUANTIFIER_RE = re.compile(
    r"[\u2200\u2203]"
    r"|\bfor (?:all|every|each|any)\b"
    r"|\bthere exists?\b"
    r"|\bfor\s+[A-Za-z]\w*\s+in\b",
    re.IGNORECASE,
)

DEFINITIONS_RE = re.compile(r"^\s*(?:#{1,6}\s*)?\**\s*definitions?\b", re.IGNORECASE | re.MULTILINE)

FALSIFIER_RE = re.compile(
    r"\bfalsifier\b|\bwould refute\b|\brefute(?:s|d)?\b|\bcounterexample\b", re.IGNORECASE
)

SCOPE_RE = re.compile(
    r"\bscope\b|\bapplies to\b|\bonly for\b|\bdoes not cover\b|\bboundary\b|\bnot claimed\b",
    re.IGNORECASE,
)

STATUS_WORDS = ("verified", "assumed", "computed", "conjectured", "open")

OVERCLAIM_RE = re.compile(
    r"\bnovel\b|\bnovelty\b|\bfirst proof\b|\bfor the first time\b|\bpeer[- ]reviewed\b"
    r"|\bbreakthrough\b|\bindependently reproduced\b|\bwe are the first\b",
    re.IGNORECASE,
)

NEGATION_RE = re.compile(r"\bnot\b|\bno\b|\bnever\b|\bnone\b", re.IGNORECASE)

VALIDATION_NOTE_RE = re.compile(r"verification is not validation", re.IGNORECASE)

FORBID_TOKENS = ("sorry", "admit", "axiom", "unsafe")
CHECKER_LANGS = {"lean", "lean4", "coq", "smt", "smt2", "isabelle", "rocq"}

ADJUDICATION_ITEMS = ("R1", "R2", "R3", "R6")

FENCE_RE = re.compile(r"^```([^\n`]*)\n(.*?)^```", re.MULTILINE | re.DOTALL)


def fenced_blocks(text: str) -> list[tuple[str, str]]:
    return [(m.group(1).strip().lower(), m.group(2)) for m in FENCE_RE.finditer(text)]


def strip_non_claims(text: str) -> str:
    """Drop fenced blocks, inline code, and quoted spans before phrase scanning."""
    text = FENCE_RE.sub(" ", text)
    text = re.sub(r"`[^`\n]*`", " ", text)
    text = re.sub(r"\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d|'[^'\n]{2,}'", " ", text)
    return text


def sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def step_blocks(text: str) -> list[str]:
    """Numbered ledger steps, keeping their wrapped continuation lines."""
    matches = list(STEP_START_RE.finditer(text))
    blocks: list[str] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        block = text[match.start() : end]
        cut = block.find("\n\n")
        if cut != -1:
            block = block[:cut]
        blocks.append(block.strip())
    return blocks


def clip(value: str, limit: int = 120) -> str:
    value = " ".join(value.split())
    return value if len(value) <= limit else value[: limit - 3] + "..."


# --------------------------------------------------------------------------- #
# V-GATE
# --------------------------------------------------------------------------- #


def check_receipt(receipt: dict) -> list[str]:
    problems: list[str] = []
    state = receipt.get("terminal_state")
    if state not in TERMINAL_STATES:
        return [
            f"V-GATE terminal_state {state!r} is not one of the approved states in SKILL.md section 6"
        ]

    replay = receipt.get("clean_replay") or {}
    if not isinstance(replay, dict):
        problems.append("V-GATE clean_replay must be an object")
        replay = {}

    if state in REPLAY_REQUIRED:
        if not replay:
            problems.append(f"V-GATE {state} requires a clean_replay record; none was supplied")
        else:
            if replay.get("accepted") is not True:
                problems.append(f"V-GATE {state} requires clean_replay.accepted = true")
            if replay.get("return_code") != 0:
                problems.append(f"V-GATE {state} requires clean_replay.return_code = 0")
            if not str(replay.get("command") or "").strip():
                problems.append(f"V-GATE {state} requires the exact replay command")
            checker = str(replay.get("checker") or replay.get("tool") or "").strip()
            if not checker:
                problems.append(f"V-GATE {state} requires the named checker/toolchain")
            digest = str(replay.get("artifact_sha256") or replay.get("proof_sha256") or "").strip()
            if not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                problems.append(f"V-GATE {state} requires a 64-hex artifact_sha256")
            if replay.get("clean") is False:
                problems.append(f"V-GATE {state} requires a clean replay, not an in-place run")
            rejected = replay.get("rejected_tokens") or []
            if rejected:
                problems.append(f"V-GATE {state} replay used forbidden tokens: {rejected}")

    if state == "COUNTEREXAMPLE_FOUND" and not (receipt.get("witness") or receipt.get("counterexample")):
        problems.append("V-GATE COUNTEREXAMPLE_FOUND requires a witness")

    if state == "UNVERIFIED" and replay.get("accepted") is True:
        problems.append("V-GATE UNVERIFIED contradicts an accepted replay in the receipt")

    return problems


def check_escapes(text: str) -> list[str]:
    problems: list[str] = []
    for lang, body in fenced_blocks(text):
        if lang not in CHECKER_LANGS:
            continue
        for token in FORBID_TOKENS:
            if re.search(rf"\b{token}\b", body):
                problems.append(
                    f"V-GATE forbidden escape '{token}' in a fenced {lang} block; "
                    "the proof must not pass through an unsafe escape"
                )
    return problems


# --------------------------------------------------------------------------- #
# R-GATE
# --------------------------------------------------------------------------- #


def check_r1(text: str) -> list[str]:
    if QUANTIFIER_RE.search(text):
        return []
    return ["R1 no quantifier or domain phrase; the claim's scope is not stated exactly"]


def check_r2(text: str) -> list[str]:
    if DEFINITIONS_RE.search(text) or STEP_TAG_RE.search(text):
        return []
    return ["R2 no definitions section and no [def] step; symbols are used before they are defined"]


def check_r3(text: str) -> list[str]:
    problems: list[str] = []
    steps = step_blocks(text)
    tagged = [p for p in steps if STEP_TAG_RE.search(p)]
    if not steps:
        return ["R3 no numbered step ledger"]
    if not tagged:
        return ["R3 numbered steps carry no justification tags ([def], [assumption], ...)"]
    for step in steps:
        count = len(STEP_TAG_RE.findall(step))
        if count == 0:
            problems.append(f"R3 untagged step: {clip(step, 90)}")
        elif count > 1:
            problems.append(f"R3 step carries {count} tags, exactly one is allowed: {clip(step, 90)}")
    return problems


def declared_state(text: str) -> str | None:
    found = {m.group(1).upper() for m in DECLARED_STATE_RE.finditer(text)}
    found &= set(TERMINAL_STATES)
    if len(found) == 1:
        return found.pop()
    return None


def check_r4(text: str) -> list[str]:
    problems: list[str] = []
    states = {m.group(1).upper() for m in DECLARED_STATE_RE.finditer(text)} & set(TERMINAL_STATES)
    if not states:
        bare = {s for s in TERMINAL_STATES if re.search(rf"\b{s}\b", text)}
        if not bare:
            problems.append("R4 no approved terminal state is named")
        elif len(bare) > 1:
            problems.append(f"R4 ambiguous terminal state; several appear: {sorted(bare)}")
    elif len(states) > 1:
        problems.append(f"R4 contradictory terminal states declared: {sorted(states)}")
    present = [word for word in STATUS_WORDS if re.search(rf"\b{word}\b", text, re.IGNORECASE)]
    if len(present) < 3:
        problems.append(
            "R4 no status breakdown; separate verified / assumed / computed / conjectured / open"
        )
    return problems


def check_r5(text: str) -> list[str]:
    problems: list[str] = []
    scan = strip_non_claims(text)
    for sentence in sentences(scan):
        low = sentence.lower()
        for phrase in BANNED_PHRASES:
            if re.search(rf"\b{re.escape(phrase)}\b", low) and not BRIDGE_RE.search(sentence):
                problems.append(
                    f"R5 banned phrase '{phrase}' without a named bridge: {clip(sentence)}"
                )
    return problems


def check_r6(text: str) -> list[str]:
    problems: list[str] = []
    if not FALSIFIER_RE.search(text):
        problems.append("R6 no falsifier: state what evidence would refute the claim")
    if not SCOPE_RE.search(text):
        problems.append("R6 no scope: state which cases the claim covers and which it does not")
    return problems


def check_r7(text: str, not_run: bool) -> list[str]:
    if not_run:
        return []
    match = REPRODUCE_RE.search(text)
    if match and match.group(1).strip():
        return []
    return ["R7 no reproduce block and no 'not run \u2014 unverified' statement"]


def check_r8(text: str) -> list[str]:
    problems: list[str] = []
    if not READER_RE.search(text):
        problems.append("R8 no reader level declared")
    first_display = DISPLAY_MATH_RE.search(text)
    prefix = text[: first_display.start()] if first_display else text
    plain = strip_non_claims(prefix)
    plain = re.sub(r"^\s*(?:#{1,6}\s*|\*\*|[-*+]\s+)", "", plain, flags=re.MULTILINE)
    body = [s for s in sentences(plain) if len(s.split()) >= 3]
    if len(body) < 3:
        problems.append(
            "R8 no plain-language summary of at least three sentences before the first display equation"
        )
    return problems


def check_r9(text: str, state: str | None) -> list[str]:
    problems: list[str] = []
    scan = strip_non_claims(text)
    for sentence in sentences(scan):
        match = OVERCLAIM_RE.search(sentence)
        if match and not NEGATION_RE.search(sentence):
            problems.append(f"R9 overclaim '{match.group(0)}' beyond the evidence: {clip(sentence)}")
    needs_note = state in REPLAY_REQUIRED or bool(re.search(r"\[verifier:", text, re.IGNORECASE))
    if needs_note and not VALIDATION_NOTE_RE.search(scan):
        problems.append(
            "R9 a checker was cited but the answer does not state that verification is not validation"
        )
    return problems


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #


def verify(
    answer: str,
    receipt: dict | None = None,
    attested: tuple[str, ...] = (),
) -> dict:
    failures: list[str] = []
    items: dict[str, str] = {}

    not_run = bool(NOT_RUN_RE.search(answer))
    state = receipt.get("terminal_state") if receipt else declared_state(answer)

    if receipt is not None:
        failures.extend(check_receipt(receipt))
    failures.extend(check_escapes(answer))

    if state in REPLAY_REQUIRED and not_run:
        failures.append(
            f"V-GATE {state} contradicts the answer's 'not run \u2014 unverified' reproduce block"
        )

    if receipt is not None:
        answer_state = declared_state(answer)
        if answer_state and answer_state != state:
            failures.append(
                f"V-GATE receipt says {state} but the answer declares {answer_state}"
            )

    per_item = {
        "R1": check_r1(answer),
        "R2": check_r2(answer),
        "R3": check_r3(answer),
        "R4": check_r4(answer),
        "R5": check_r5(answer),
        "R6": check_r6(answer),
        "R7": check_r7(answer, not_run),
        "R8": check_r8(answer),
        "R9": check_r9(answer, state),
    }

    for name, problems in per_item.items():
        if problems:
            items[name] = "fail"
            failures.extend(problems)
        elif name in ADJUDICATION_ITEMS and name not in attested:
            items[name] = "review"
        else:
            items[name] = "pass"

    v_failed = any(f.startswith("V-GATE") for f in failures)
    r_failed = any(item == "fail" for name, item in items.items() if name.startswith("R"))
    review = any(item == "review" for item in items.values())

    if failures:
        result = "FAIL"
    elif review:
        result = "REVIEW"
    else:
        result = "PASS"

    reproduce = ""
    matches = REPRODUCE_RE.findall(answer)
    if matches:
        line = matches[-1].strip().strip("*")
        command = re.findall(r"`([^`\n]+)`", line)
        reproduce = command[0].strip() if command else line.strip("`").rstrip(".")
    elif not_run:
        reproduce = "not run \u2014 unverified"

    digest = ""
    if receipt:
        replay = receipt.get("clean_replay") or {}
        if isinstance(replay, dict):
            digest = str(replay.get("artifact_sha256") or replay.get("proof_sha256") or "")

    reader = ""
    readers = re.findall(
        r"^\s*(?:[-*+]\s*)?\**\s*reader\s*\**\s*[:=\u2014-]\s*(.+)$",
        answer,
        re.IGNORECASE | re.MULTILINE,
    )
    if readers:
        reader = readers[-1].strip().strip("*")

    return {
        "gate": "SIGMASOLVE",
        "result": result,
        "v_gate": "fail" if v_failed else "pass",
        "r_gate": "fail" if r_failed else ("review" if review else "pass"),
        "terminal_state": state,
        "items": items,
        "failures": failures,
        "adjudication_required": [n for n, v in items.items() if v == "review"],
        "attested": sorted(attested),
        "reproduce": reproduce,
        "artifact_sha256": digest or "n/a",
        "reader": reader or "not stated",
    }


def format_receipt(report: dict) -> str:
    lines: list[str] = [f"SIGMASOLVE: {report['result']}"]
    lines.append(f"terminal_state: {report['terminal_state'] or 'not stated'}")
    lines.append(f"V-GATE: {report['v_gate']}")
    lines.append(f"R-GATE: {report['r_gate']}")
    lines.append("  ".join(f"{name} {report['items'][name]}" for name in report["items"]))
    if report["adjudication_required"]:
        items = " ".join(report["adjudication_required"])
        lines.append(
            f"adjudication_required: {items} (check them, then re-run with --attest {items})"
        )
    if report["failures"]:
        lines.append("failing: " + ", ".join(sorted({f.split()[0] for f in report["failures"]})))
        lines.append("reason:")
        lines.extend(f"  - {failure}" for failure in report["failures"])
        lines.append("required_fix: repair the failing items and re-run the gate")
    lines.append(f"reproduce: {report['reproduce'] or 'not stated'}")
    lines.append(f"artifact_sha256: {report['artifact_sha256']}")
    lines.append(f"reader: {report['reader']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check a SigmaSolve answer and receipt against V-GATE and R-GATE."
    )
    parser.add_argument("answer", nargs="?", help="rendered answer file; omit to read stdin")
    parser.add_argument("--receipt", help="result/clean-replay JSON bundle")
    parser.add_argument(
        "--attest",
        nargs="+",
        metavar="ITEM",
        default=[],
        help=f"items you checked by hand: {', '.join(ADJUDICATION_ITEMS)}",
    )
    parser.add_argument("--json", action="store_true", help="emit the machine-readable report")
    args = parser.parse_args(argv)

    unknown = [item for item in args.attest if item not in ADJUDICATION_ITEMS]
    if unknown:
        print(f"error: cannot attest {unknown}; only {list(ADJUDICATION_ITEMS)} need adjudication", file=sys.stderr)
        return 3

    try:
        answer = (
            Path(args.answer).read_text(encoding="utf-8")
            if args.answer
            else sys.stdin.read()
        )
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    receipt = None
    if args.receipt:
        try:
            receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"error: receipt unreadable: {exc}", file=sys.stderr)
            return 3

    report = verify(answer, receipt, tuple(args.attest))
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_receipt(report))
    return {"PASS": 0, "FAIL": 1, "REVIEW": 2}[report["result"]]


if __name__ == "__main__":
    sys.exit(main())
