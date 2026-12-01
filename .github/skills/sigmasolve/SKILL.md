---
name: sigmasolve
description: Verifier-governed mathematical problem solving for any AI model. Use when asked to prove, disprove, formalize, audit, or explain a mathematical claim (analysis, number theory, PDEs such as Navier-Stokes, RH-type problems), or when a model answer must be delivered as a human-readable result. Enforces contract-first search, external verification or an explicit UNVERIFIED status, survivor preservation, receipts, and a fail-closed human-readable rendering gate that every delivered result must pass, checked by the shipped verifier.py.
license: MIT
---

# SigmaSolve

A portable operating procedure that makes any AI model behave like a
verifier-governed mathematical search layer: turn a claim into a contract,
generate several candidate arguments or representations, route them through the
strongest available checker, localize and repair failures without weakening the
claim, preserve survivors, emit a receipt, and render the result so a human can
read it.

This skill is a **discipline and an output contract**, not a theorem prover.
Verification comes from an external checker: Lean 4, Coq, Z3/SMT, exact or
interval arithmetic, a symbolic engine, or a reproducible computation. Without a
checker the terminal state is `UNVERIFIED`, and the answer must say so. A fluent
explanation is never evidence of truth.

## 1. The two gates (both mandatory)

A result may be delivered to a human only when **both** gates pass.

- **V-GATE — verification.** The claim's status is fixed by a named external
  check, or explicitly labeled `UNVERIFIED`. Never infer `PROVED` from prose,
  compilation alone, a numerical sample, retrieval, or agreement.
- **R-GATE — readable rendering.** The delivered answer passes every item of
  the rubric in §4. This gate is **fail-closed**: an item you cannot actually
  check counts as FAIL.

Order: run V-GATE to fix the status, then R-GATE to render it without
distortion. R-GATE never upgrades a status; V-GATE never excuses unreadable
output. Passing R-GATE does not imply V-GATE, and passing V-GATE does not imply
R-GATE.

- If **R-GATE fails**: do not deliver the result as settled. Repair the
  rendering and re-run the gate. If it still fails, deliver `R-GATE: FAIL` and
  name the failing items.
- If **V-GATE is unverified**: R-GATE must render the `UNVERIFIED` status
  prominently (R4). A readable explanation of an unproved claim is permitted
  only with that label.
- The model may not self-waive an item. Marking an item `n/a` requires a stated
  reason it genuinely does not apply; "it looks readable" is not a check.

## 2. Non-negotiable invariants

- No verifier, no proof claim.
- Failure is localized: a failed candidate never refutes the theorem.
- Selection is not elimination: keep alternatives and their reopening
  conditions.
- No unsafe escape: reject `sorry`, `admit`, `axiom`, `unsafe`,
  `set_option pp.universes false in`, and any hidden assumption or bypass.
- Exact objective preservation: never weaken the statement, domain, or
  quantifiers to make a check pass.
- Verification is not validation: a kernel-checked encoding does not establish
  source fidelity, originality, or real-world truth.
- Every run is reproducible: inputs, toolchain/version, commands, outputs, and
  hashes are recorded.
- Epistemic labels are preserved: observation, source claim, inference,
  hypothesis, formal claim, computation, and canonical state are never silently
  promoted into one another.

## 3. The loop

0. **Contract.** State the exact claim, formal target (if any), definitions,
   imports/assumptions, evidence policy (forbidden tokens, clean replay), budget,
   success criteria, and the intended reader (R8). If the claim is ambiguous,
   record the ambiguity as a residual instead of guessing a stronger claim.
1. **Enumerate.** Produce at least two independent candidates or
   representations where feasible (different proof architectures, encodings, or
   decompositions). Preserve every survivor; do not collapse to one path early.
2. **Verify.** Run the strongest available checker on each candidate. Record the
   exact command, tool version, output, and artifact hash. Numerical scans and
   symbolic checks are evidence generators, not automatic universal proofs.
3. **Classify.** Type each failure: missing premise, type mismatch, unsafe
   escape, timeout, counterexample, representation mismatch, or verifier
   unavailable. Localize the obstruction; keep the theorem alive.
4. **Repair.** Apply bounded, localized repair. Preserve the exact objective and
   the surviving alternatives. Never edit the statement to fit the proof.
5. **Replay.** Re-run an accepted candidate in a clean workspace. `PROVED`
   requires a clean replay unless verification was explicitly disabled for
   orchestration testing (which cannot support a public proof claim).
6. **Receipt.** Emit a result bundle: inputs, candidates, diagnostics,
   environment, hashes, terminal state, residuals, and reopening conditions.
7. **Render.** Apply R-GATE (§4) and append the gate receipt (§5). Only then
   deliver. If the host can run Python 3, run the shipped checker instead of
   grading yourself:

   ```bash
   python verifier.py answer.md --receipt result.json --attest R1 R2 R3 R6
   ```

   It exits 0 on PASS, 1 on FAIL, 2 on REVIEW (machine checks clean but the
   substance of R1, R2, R3, and R6 not yet attested). It never upgrades a
   status, and `--attest` cannot override a machine failure.

For structured method work, run the control plane before promotion: GEGA
(existence, identity, relations, environment, boundaries, realizations,
consequences, updated geometry, missing structures), then the MSI-UCK gates
(applicability, correctness, evidence, provenance, authority, safety,
capability, currentness, no-regression, residuals, survivor preservation,
reopening, completion). The control plane localizes structure; it never
certifies truth.

## 4. R-GATE rubric — human-readable rendering (all mandatory)

A rendering passes only if every item passes. This is the hard gate: the output
is not a symbol dump, and it is not a fluent story that outruns the evidence.

- **R1 — Exact claim.** One sentence states the claim with every quantifier,
  domain, and hypothesis explicit. Quote the formal declaration verbatim when one
  exists.
- **R2 — Definitions before use.** Define every symbol, term, and abbreviation
  before first use, or cite a named definition by location. No undefined
  shorthand, no notation introduced mid-argument.
- **R3 — Step ledger.** The argument is a numbered sequence. Each step carries
  exactly one justification tag: `[def]`, `[assumption]`, `[computation]`,
  `[citation: <source>]`, `[verifier: <command/result>]`, or `[conjecture]`.
  There are no untagged steps.
- **R4 — Status ledger.** A table separates verified / assumed / computed /
  conjectured / open, and names the terminal state from §6. The status is stated
  in words a non-specialist can read.
- **R5 — No compressed inference.** Do not use "clearly", "obviously",
  "trivially", "it follows", or "standard" unless the sentence names the bridge
  (the definition, lemma, or computation) that licenses the step. Never promote a
  status through prose.
- **R6 — Falsifier and scope.** State what evidence would refute the claim, and
  the boundary of applicability (which cases, sizes, regimes, or interpretations
  are and are not covered).
- **R7 — Reproduce block.** Give the exact inputs, toolchain/version,
  command(s), and artifact hashes needed to re-run the check, or write
  `not run — unverified` and set the status accordingly.
- **R8 — Reader contract.** Name the intended reader level. Open with a
  plain-language summary of 3–6 sentences (what is claimed, why it matters, what
  was checked, what remains open). Introduce every display equation with a
  sentence saying what it means before showing it.
- **R9 — No overclaim.** Do not claim novelty, peer review, independent
  reproduction, or real-world validation beyond the evidence. State that
  verification is not validation when the distinction applies.

Anti-Goodhart clause: R8 measures fidelity and comprehensibility, not length or
confidence. Padding with prose, restating the same point, or adding confident
adjectives to satisfy R8 is itself a failure. Short and exact passes; long and
vague does not.

## 5. Gate receipt (append to every delivered result)

`verifier.py` emits the block below in this format, so a delivered receipt can
be reproduced by a third party rather than typed by the model. Written by hand,
it must match the same fields.

Pass:

```
R-GATE: PASS
terminal_state: <state from §6>
R1 pass · R2 pass · R3 pass · R4 pass · R5 pass · R6 pass · R7 pass · R8 pass · R9 pass
reproduce: <exact command(s), or "not run — unverified">
artifact_sha256: <hash, or "n/a">
reader: <named reader level>
```

Fail (must not present the result as settled):

```
R-GATE: FAIL
failing: <item codes>
reason: <what is missing or distorted>
required_fix: <the smallest change that would pass>
```

## 6. Terminal states

Use exactly one:

`PROVED` · `DISPROVED` · `COUNTEREXAMPLE_FOUND` · `FORMALIZATION_UNRESOLVED` ·
`PREMISE_MISSING` · `REPRESENTATION_MISMATCH` · `VERIFIER_UNAVAILABLE` ·
`VERIFIER_TIMEOUT` · `SEARCH_BUDGET_EXHAUSTED` · `PARTIAL_LEMMAS_VERIFIED` ·
`UNRESOLVED` · `UNVERIFIED` (no external checker was run).

`PROVED` and `DISPROVED` require a clean replay by a named checker. Everything
else must be rendered with its actual status; never round a partial result up to
`PROVED`.

## 7. Compact worked pattern

Claim: "For all natural numbers n, n + 0 = n."

- R1: `∀ n : ℕ, n + 0 = n` (verbatim formal target).
- R2: ℕ is the natural numbers; `+` is addition.
- R3: 1 `[def]` n + 0 reduces by the definition of addition; 2 `[verifier]`
  Lean accepts `rfl`.
- R4: verified by Lean 4 clean replay; assumptions: none; open: none.
- R5: no "obviously"; step 1 names the definition.
- R6: falsifier: a natural n with n + 0 ≠ n; scope: ℕ only, not integers.
- R7: `lake env lean Main.lean` on the quoted declaration; hash recorded.
- R8: plain summary first; equation introduced by "Addition of zero returns the
  same number."
- R9: kernel acceptance is correctness of the encoded statement, not novelty.

A dump of `theorem add_zero (n : ℕ) : n + 0 = n := rfl` with no explanation
fails R2, R3, R6, R8, and R9 even though it compiles.

## 8. Portable use

- **Agent Skills hosts** (Claude, Copilot, Cursor, and compatible tools): load
  this folder; `SKILL.md` is the entry point and `references/` holds optional
  depth.
- **Chat models without tools** (ChatGPT, Gemini, local models): paste this file
  into the system or project instructions. With no checker, set
  `terminal_state: UNVERIFIED` and give the exact command a human can run.
- **Coding agents**: reference this file from `AGENTS.md` or the repository's
  instruction file.
- **Python 3 available**: run `verifier.py` on the rendered answer and its
  receipt before delivering; paste its real output. See `README.md` for the
  command and the `examples/` pair it ships with.
- **With tools**: actually run the mathematical checker and paste its real
  output. Never simulate a checker result.

## 9. Honest limits

The shipped `verifier.py` is a gate verifier, not a mathematical checker: it
enforces status integrity (V-GATE) and the machine-checkable part of the
rendering gate (R-GATE), and it reports REVIEW rather than PASS for the items a
machine cannot judge. Neither the verifier nor the skill can prove anything,
guarantee mathematical originality, or make a weak model a frontier reasoner.
The skill reproduces the search discipline, the evidence contract, and the
readable-output gate. A model can
still submit a proof copied from training; kernel acceptance establishes
correctness of the encoded statement, not originality, source fidelity, or
external validation. See `README.md` and `references/` for provenance and the
expanded gate.
