# Result: admissible operations preserve standing (Σᴿ core)

Summary. This note reports one theorem from the repository's Standing Algebra
core, quoted exactly as it is formalized. The statement says that any operation
the core calls admissible cannot lower an agent's standing, and it holds because
the ALRP axiom defines admissibility that way. The proof was replayed by the
Lean 4.35.0 kernel on a clean copy of the source file, and the file hash is
recorded so the replay can be repeated. The claim covers the encoded statement
only: it does not establish that the encoding is a faithful transcription of the
manuscript, and verification is not validation.

Reader: a reader who knows what a function is and has seen Lean accept a theorem.

## Claim (R1)

For every operation F, if F is admissible then F preserves standing, where
preserving standing means that for every agent a the standing of a is at most
the standing after F is applied:

    theorem admissible_preserves_standing :
      ∀ F : Operation,
        Admissible F → StandingPreserved F

quoted verbatim from `SigmaR/StandingAlgebra_FormalCore.lean`, lines 265-270.

## Definitions (R2)

- `Agent` and `Operation` are the core's two primitive types (lines 48-49).
- `σ : Agent → Nat` is standing: a natural number assigned to each agent (line 55).
- `apply : Operation → Agent → Agent` applies an operation to an agent (line 90).
- `Admissible : Operation → Prop` is the admissibility predicate (line 141).
- `StandingPreserved F` is defined as `∀ a, σ a ≤ σ (apply F a)` (lines 258-259).

## Argument (R3)

1. `[def]` Unfolding `StandingPreserved` turns the goal into `∀ a, σ a ≤ σ (apply F a)`.
2. `[citation: SigmaR/StandingAlgebra_FormalCore.lean:182, axiom ALRP]` ALRP
   states that for every admissible F and every agent a, σ a ≤ σ (apply F a).
3. `[verifier: lean StandingAlgebra_FormalCore.lean, exit 0]` The kernel accepts
   the file, so applying step 2 to the goal discharges it.

## Status (R4)

Verified: the quoted theorem, by a clean Lean 4.35.0 replay of the source file.
Assumed: the core axioms for `Agent`, `Operation`, `σ`, `apply`, `Admissible`,
and ALRP exactly as the repository states them. Computed: none. Conjectured:
none. Open: whether those axioms transcribe the manuscript faithfully, which
this check does not test.

Terminal state: PROVED

## Falsifier and scope (R6)

Falsifier: an admissible operation F and an agent a with σ (apply F a) < σ a.
Scope: the encoded core only. Nothing is claimed about operations outside the
`Operation` type, about agents outside `Agent`, or about any standing value not
produced by `σ`.

## Reproduce (R7)

Reproduce: `lean SigmaR/StandingAlgebra_FormalCore.lean` with Lean 4.35.0 on a clean copy of the file; the source hash is recorded in the appended gate receipt.

## Overclaim (R9)

Kernel acceptance confirms the encoded statement. It is not evidence of novelty,
peer review, independent reproduction, or fidelity to the manuscript, so the
note says plainly that verification is not validation.
