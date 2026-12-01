# End-to-end validation

This directory answers one question: can this collection actually deliver a
result that is proved, backed by a real checker run, sourced, and readable?

`run_validation.py` runs every case end to end. It invokes a real external
checker on a real input, builds the receipt from that checker's own output, puts
the rendered answer and the receipt through `verifier.py`, and writes the
delivered answer with the verifier's receipt appended.

| Case | Checker | Terminal state | What it shows |
|---|---|---|---|
| `lean-admissible-preserves-standing` | Lean 4 kernel replay of `SigmaR/StandingAlgebra_FormalCore.lean` | `PROVED` | a theorem from this repository's own formalization, proved by the kernel on a clean copy |
| `z3-legitimate-preserves-standing` | Z3, `unsat` of the negated claim | `PROVED` | a consequence of two transcribed Σᴿ axioms, decided by SMT |
| `z3-strict-increase-counterexample` | Z3, `sat` plus a model | `COUNTEREXAMPLE_FOUND` | a plausible strengthening refuted with a witness |
| `open-claim-unverified` | none | `UNVERIFIED` | an open claim rendered honestly instead of rounded up |
| `symbol-dump` (negative control) | none | rejected | a bare proof term fails the gate |

Each delivered answer is a complete result: plain summary, exact claim, defined
terms, tagged step ledger, status ledger, falsifier and scope, reproduce block,
and the gate receipt that `verifier.py` printed.

## Run it

```bash
python .github/skills/sigmasolve/examples/validation/run_validation.py --out /tmp/sigmasolve-validation
```

Exit code 0 means every case behaved as recorded. The checker cases are skipped
when `lean` or `z3` is not on `PATH`; `--no-checkers` skips them deliberately, and
the unverified case plus the negative control still run.

Both checkers are easy to get without touching the host:

```bash
docker run --rm -v "$PWD":/src:ro -v lean:/root/.elan -v /tmp/out:/out \
  -e PATH=/root/.elan/bin:/usr/local/bin:/usr/bin:/bin -w /src python:3.12-slim \
  sh -c 'curl -sSfL https://elan.lean-lang.org/elan-init.sh | sh -s -- -y --default-toolchain none >/dev/null &&
         elan toolchain install leanprover/lean4:v4.35.0 &&
         pip install -q z3-solver &&
         python .github/skills/sigmasolve/examples/validation/run_validation.py --out /out'
```

The toolchain version comes from `lean-toolchain` in the repository root, so the
replay matches the version the rest of the formalization is pinned to.

## What a run produces

```
<out>/<case>/answer.md      the delivered answer, with the verifier's receipt appended
<out>/<case>/receipt.json   the receipt built from the checker's own output
```

The receipt records the checker and its version, the exact command, the return
code, the artifact hash, the source path and hash, and — for the refuted claim —
the model that serves as the witness.

## What this does not establish

- **Encoding fidelity.** Lean acceptance and Z3 `unsat` decide the encoded
  statements. Whether the encoding transcribes the manuscripts faithfully is a
  separate question, and every answer here says so.
- **Originality or external validation.** Nothing here is evidence of novelty,
  peer review, or independent reproduction.
- **Universality.** A finite checker run decides what it ran on. The open-claim
  case exists to keep that boundary visible.
