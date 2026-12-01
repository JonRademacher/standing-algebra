# SigmaSolve skill

A portable, model-neutral skill that makes any AI model operate as a
verifier-governed mathematical search layer and deliver every result through a
mandatory, fail-closed human-readable rendering gate.

## Files

- `SKILL.md` — the self-contained skill. This is the file to install.
- `verifier.py` — the shipped gate verifier: standard-library Python 3, no
  install step. Checks a rendered answer and its receipt against V-GATE and the
  machine-checkable part of R-GATE.
- `references/reader-gate.md` — expanded R-GATE rubric, banned-phrase table,
  worked FAIL/PASS example, and receipt schema.
- `references/protocol.md` — contracts, records, result bundle, and the mapping
  to the executable `sigmasolve` package in this repository.
- `examples/` — a passing answer with its receipt, and a failing symbol dump,
  used by `Tests/test_sigmasolve_skill_verifier.py`.
- `examples/validation/` — end-to-end validation: real Lean and Z3 runs, their
  receipts, and the delivered answers that passed the gate. See its `README.md`.

## Install in any AI model

- **Agent Skills hosts** (Claude, Copilot, Cursor, and compatible tools): add
  this folder to the host's skills directory. `SKILL.md` is the entry point; the
  host may load `references/` on demand.
- **Chat models without tools** (ChatGPT, Gemini, local models): paste the
  contents of `SKILL.md` into the system prompt, custom instructions, or project
  knowledge. No SDK or network access is required.
- **Coding agents**: reference `.github/skills/sigmasolve/SKILL.md` from
  `AGENTS.md` or the repository's instruction file.
- **Tools available**: the model should actually run the named checker and paste
  its real output. Without a checker, the terminal state is `UNVERIFIED` and the
  answer must say so.

## Run the verifier

No install step: Python 3 and the standard library only.

```bash
python verifier.py answer.md --receipt result.json
python verifier.py answer.md --receipt result.json --attest R1 R2 R3 R6
python verifier.py answer.md --json
```

It reads the rendered answer, plus the result bundle when one exists, and
reports one of three outcomes:

| Result | Exit | Meaning |
|---|---|---|
| `PASS` | 0 | V-GATE and every R-GATE item passed, and R1, R2, R3, R6 were attested. |
| `REVIEW` | 2 | No machine-detectable failure, but the substance of R1, R2, R3, R6 is not yet attested. Not a pass. |
| `FAIL` | 1 | At least one item failed, or the receipt contradicts the answer. |

What it enforces: an approved terminal state; a clean replay with a named
checker, exact command, return code 0, and artifact hash for `PROVED` and
`DISPROVED`; a witness for `COUNTEREXAMPLE_FOUND`; no `sorry`/`admit`/`axiom`/
`unsafe` in a fenced checker block; no banned phrase without a named bridge; one
tag per numbered step; a declared reader and a plain summary before the first
display equation; falsifier and scope; a reproduce block; and no overclaim.
`--attest` records that you checked R1, R2, R3, R6 by hand; it never overrides a
machine failure.

Try it on the shipped pair:

```bash
python verifier.py examples/answer-pass.md --receipt examples/receipt-pass.json --attest R1 R2 R3 R6  # PASS
python verifier.py examples/answer-fail.md                                                          # FAIL
```

## What the skill guarantees, and what it does not

It guarantees a procedure and an output contract: contract-first search,
survivor preservation, localized repair, clean replay, receipts, and a
human-readable result that must pass R-GATE before delivery — with `verifier.py`
checking the mechanical part of that gate instead of leaving it to the model's
own judgment.

It does not supply a mathematical checker, guarantee originality, or make a weak
model a frontier reasoner. Verification comes from Lean 4, Coq, Z3/SMT, exact or
interval arithmetic, a symbolic engine, or a reproducible computation. A fluent
explanation is never evidence of truth; verification is not validation.

## Relationship to the code

The `SigmaSolve/` package in this repository is the executable implementation:
`ProblemContract -> propose -> verify -> classify -> repair -> replay -> receipt`.
This skill is the portable distillation of that method plus the R-GATE output
gate, which the package's result bundle does not itself enforce. The skill is
additive and does not modify the package.

## Provenance

Derived from the SigmaSolve design invariants, terminal states, and result-bundle
format in `SigmaSolve/SigmaSolve/`, including the RH contract/receipt corpus under
`SigmaSolve/SigmaSolve/tests/SigmaSolve-RH-Paper-Ingestion/`. The receipts there
show the intended honesty pattern: explicit terminal states, counts of what was
actually checked, and `global_RH: UNRESOLVED` where the global claim was not
established.

## Self-check

```bash
python verifier.py examples/answer-fail.md          # exits 1, names the failing items
python verifier.py examples/answer-pass.md --receipt examples/receipt-pass.json  # exits 2, REVIEW
python verifier.py examples/answer-pass.md --receipt examples/receipt-pass.json --attest R1 R2 R3 R6  # exits 0, PASS
```

From this repository root the same checks run as
`python -m unittest Tests.test_sigmasolve_skill_verifier -v`.
