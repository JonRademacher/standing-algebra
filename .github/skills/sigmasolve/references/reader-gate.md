# R-GATE — expanded human-readable rendering gate

R-GATE is the mandatory, fail-closed check that turns a solver result into an
answer a human can actually read without losing or inflating its meaning. It is
the second of the two gates in `SKILL.md`. V-GATE fixes the status; R-GATE
renders that status faithfully.

## Failure modes this gate exists to stop

1. **Symbol dump.** Raw Lean/Coq/SMT output, a bare proof term, or a wall of
   notation with no statement of what it means.
2. **Fluent overclaim.** A confident narrative that implies a proof, a
   discovery, or a validation the evidence does not support.
3. **Status laundering.** A partial or numerical result rounded up to `PROVED`
   by tone, layout, or omission.
4. **Hidden assumption.** An axiom, imported lemma, or modelling choice that is
   used but not disclosed.
5. **Unfalsifiable prose.** A claim with no stated scope and no description of
   what would refute it.
6. **Goodhart padding.** Long, confident text that satisfies "explain it" by
   volume rather than by precision.

## How to check each item

### R1 — Exact claim
Test: could a reader who disagrees point to the exact proposition? If the claim
is only implied by the surrounding prose, it fails. Quantifier order matters:
`∀ ε ∃ δ` is not `∃ δ ∀ ε`.

### R2 — Definitions before use
Test: scan left to right. Does any symbol, subscript, or abbreviation appear
before it is defined or cited? Does the reader have to infer a definition from
context? If yes, fail.

### R3 — Step ledger
Test: number the argument. Every step must have exactly one tag. A step tagged
`[computation]` must show the computation or its reproducible command. A step
tagged `[citation: ...]` must name a locatable source. An untagged step, or a
step that hides several inferences under one tag, fails.

### R4 — Status ledger
Test: is there an explicit separation of what is verified, assumed, computed,
conjectured, and open? Is the terminal state one of the approved names? Is the
status readable by a non-specialist? A result presented without its status
fails.

### R5 — No compressed inference
Test: search for the banned phrases below. Each occurrence must be followed by
the named bridge that licenses the step; otherwise fail.

| Banned phrase | Required replacement |
|---|---|
| "clearly" | name the definition or lemma that makes it immediate |
| "obviously" | state the observation and why it holds |
| "trivially" | give the one-line argument |
| "it follows" | name the implication and its premises |
| "standard" | cite the standard result by name and location |
| "one can show" | show it, or mark it `[conjecture]` |

### R6 — Falsifier and scope
Test: can the reader state a concrete observation that would change the verdict?
Can the reader state which cases are outside the claim? A universal claim with
no falsifier and no boundary fails.

### R7 — Reproduce block
Test: could an independent person re-run the check from the block alone? It must
contain inputs, toolchain/version, command(s), and hashes. If no check was run,
it must say `not run — unverified`, and R4 must reflect `UNVERIFIED`.

### R8 — Reader contract
Test: name the reader level. Does the opening 3–6 sentences let that reader
follow what is claimed, why it matters, what was checked, and what is open? Is
every display equation introduced by a sentence before it appears? A document
that opens with notation fails.

### R9 — No overclaim
Test: does any sentence assert novelty, peer review, independent reproduction,
or real-world applicability that the evidence does not contain? Does the answer
state "verification is not validation" where the distinction applies? If not,
fail.

## Scoring

All-or-nothing. There is no partial pass and no weighted average: a single
mandatory failure fails the gate. This is deliberate — a readable document that
misstates its status is worse than an unreadable one that does not.

## Worked example — FAIL then PASS

**Claim.** For every real x, x² ≥ 0.

**FAIL (symbol dump + compressed inference).**

```
example (x : ℝ) : x^2 ≥ 0 := sq_nonneg x
Clearly true since squares are nonnegative.
```

Fails: R1 (no explicit quantifier/domain in prose), R2 (ℝ, `^`, `sq_nonneg`
undefined), R3 (no step ledger), R5 ("clearly"), R6 (no falsifier/scope), R8 (no
plain summary), R9 (no verification/validation distinction). It compiles, but it
is not a human-readable result.

**PASS.**

- **Claim (R1).** For every real number x, the square of x is at least zero:
  `∀ x : ℝ, x^2 ≥ 0`.
- **Definitions (R2).** ℝ is the set of real numbers; `x^2` means x·x; `≥` is
  the usual order on ℝ.
- **Argument (R3).**
  1. `[def]` For any real x, x² = x·x.
  2. `[citation: ordered-field axiom]` A product of two nonnegative reals is
     nonnegative.
  3. `[computation]` If x ≥ 0 then x·x ≥ 0 by step 2; if x < 0 then −x > 0 and
     x·x = (−x)·(−x) ≥ 0 by step 2.
  4. `[verifier]` Lean 4 accepts `sq_nonneg x` for the quoted declaration.
- **Status (R4).** Verified by Lean 4 clean replay. Assumed: the ordered-field
  axioms of ℝ. Computed: none. Conjectured: none. Open: none.
  Terminal state: `PROVED`.
- **No compressed inference (R5).** No banned phrase; each step names its
  bridge.
- **Falsifier and scope (R6).** Falsifier: a real x with x² < 0. Scope: real
  numbers under the usual order; not complex numbers.
- **Reproduce (R7).** Declaration quoted verbatim; command
  `lake env lean Main.lean`; Lean toolchain version recorded; source hash
  recorded.
- **Reader contract (R8).** Written for a reader who knows what a real number
  is. Summary: "Squaring any real number cannot give a negative result, because
  a product of two numbers with the same sign is nonnegative. Lean confirms the
  formal statement; this is a basic fact, not a new result."
- **No overclaim (R9).** Kernel acceptance confirms the encoded statement, not
  novelty or external validation.

Receipt:

```
R-GATE: PASS
terminal_state: PROVED
R1 pass · R2 pass · R3 pass · R4 pass · R5 pass · R6 pass · R7 pass · R8 pass · R9 pass
reproduce: lake env lean Main.lean (Lean 4.x, declaration quoted above)
artifact_sha256: <recorded>
reader: reader who knows the definition of a real number
```

## Machine-checkable subset

Where a host can run code, `verifier.py` in this skill directory performs the
checks below and reports a receipt in the schema at the end of this file.

- R1: at least one quantifier or domain phrase.
- R2: a definitions section or at least one `[def]` step.
- R3: numbered steps, each carrying exactly one tag.
- R4: one declared terminal state from `SKILL.md` §6 plus a verified / assumed /
  computed / conjectured / open breakdown.
- R5: banned-phrase scan, requiring a bridge tag or `by the definition|lemma|
  theorem` in the same sentence, with code spans and quoted text skipped.
- R6: a falsifier and a scope.
- R7: a reproduce block, or the exact string `not run — unverified`.
- R8: a declared reader level and at least three plain sentences before the
  first display equation.
- R9: no unnegated overclaim, and `verification is not validation` wherever a
  checker is cited.

A passing scan is not a passing gate: the substance of R1, R2, R3, and R6 is not
machine-judgeable, so the verifier reports `REVIEW` (exit 2) until the caller
attests those items with `--attest`, and attestation never overrides a machine
failure. A hit is a prompt for manual
adjudication, not an automatic fail: a banned word used in meta-discussion
("this is a basic fact, not a new result") is allowed, while the same word used
to license an inference is not.

## Gate receipt schema

```json
{
  "gate": "R-GATE",
  "result": "PASS",
  "terminal_state": "PROVED",
  "items": {
    "R1": "pass", "R2": "pass", "R3": "pass", "R4": "pass", "R5": "pass",
    "R6": "pass", "R7": "pass", "R8": "pass", "R9": "pass"
  },
  "reader": "reader who knows the definition of a real number",
  "reproduce": "lake env lean Main.lean",
  "artifact_sha256": "…"
}
```

For a failure, replace `result` with `"FAIL"`, set the failing items to
`"fail"`, and add `"reason"` and `"required_fix"`.

`verifier.py --json` emits these fields under `"gate": "SIGMASOLVE"`, adds
`v_gate`, `r_gate`, `failures`, `adjudication_required`, and `attested`, and uses
`"result": "REVIEW"` when the machine checks pass but R1, R2, R3, and R6 have
not been attested. A `REVIEW` receipt is not a pass and must not be delivered as
settled.
