# SigmaSolve skill

A portable, model-neutral skill that makes any AI model operate as a
verifier-governed mathematical search layer and deliver every result through a
mandatory, fail-closed human-readable rendering gate.

## Files

- `SKILL.md` — the self-contained skill. This is the file to install.
- `references/reader-gate.md` — expanded R-GATE rubric, banned-phrase table,
  worked FAIL/PASS example, and receipt schema.
- `references/protocol.md` — contracts, records, result bundle, and the mapping
  to the executable `sigmasolve` package in this repository.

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

## What the skill guarantees, and what it does not

It guarantees a procedure and an output contract: contract-first search,
survivor preservation, localized repair, clean replay, receipts, and a
human-readable result that must pass R-GATE before delivery.

It does not supply a verifier, guarantee originality, or make a weak model a
frontier reasoner. Verification comes from Lean 4, Coq, Z3/SMT, exact or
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

To verify the skill, apply R-GATE to one of your own answers and confirm that a
deliberate symbol dump fails while a rendered version passes. The worked example
in `references/reader-gate.md` gives a concrete FAIL and PASS pair.
