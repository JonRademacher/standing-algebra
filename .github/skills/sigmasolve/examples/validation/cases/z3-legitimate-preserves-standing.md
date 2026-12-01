# Result: legitimate operations preserve standing in the encoded theory

Summary. This note reports a consequence of two axioms that the repository's SMT
encoding states: admissible operations never lower standing, and legitimate
operations are admissible. Together they say that legitimate operations never
lower standing either. Z3 5.4.1 was asked whether the negation of that
consequence is satisfiable and answered `unsat`, which means the encoded theory
entails it. The result is a decision about the encoded formula, not about the
manuscript behind it, and verification is not validation.

Reader: a reader who knows what a first-order theory is and has run an SMT solver once.

## Claim (R1)

In the encoded theory, for every operation F and every agent a, if F is
legitimate then applying F does not lower the standing of a:

$$ \forall F : Operation,\ \forall a : Agent,\ \mathrm{Legitimate}(F) \Rightarrow \sigma(\mathrm{Apply}(F,a)) \ge \sigma(a) $$

## Definitions (R2)

- `Agent` and `Operation` are the encoding's uninterpreted sorts.
- `sigma : Agent → Int` is standing; `Apply : Operation × Agent → Agent` applies
  an operation to an agent.
- `Admissible` and `Legitimate` are uninterpreted predicates on operations.
- The encoded theory consists of two axioms: ALRP, and the invariant that every
  legitimate operation is admissible.

## Argument (R3)

1. `[assumption]` ALRP is transcribed from `Z3 SMT-LIB/StandingAlgebraCoreSMTLIB.smt2`.
2. `[assumption]` The invariant "legitimate implies admissible" is transcribed
   from `Z3 SMT-LIB/StandingAlgebraBasics.smt2`, Derived Property 1.
3. `[verifier: z3 -smt2 standing_preservation.smt2, unsat]` Z3 reports `unsat`
   for the negation of the claim, so steps 1 and 2 entail it.

## Status (R4)

Verified: the entailment, by Z3 5.4.1 returning `unsat` for the negated claim.
Assumed: the two transcribed axioms and the encoding itself. Computed: none.
Conjectured: none. Open: whether the encoding matches the manuscript, which an
SMT decision does not test.

Terminal state: PROVED

## Falsifier and scope (R6)

Falsifier: an interpretation of the encoding that satisfies ALRP and the
invariant while some legitimate operation lowers an agent's standing; Z3 found
none, which is what `unsat` reports. Scope: the encoded first-order theory only.

## Reproduce (R7)

Reproduce: `z3 -smt2 standing_preservation.smt2` with Z3 5.4.1; the file hash is recorded in the appended gate receipt.

## Overclaim (R9)

An `unsat` answer is a decision about the encoded formula. It is not novelty,
peer review, or a proof of the source manuscript, and verification is not
validation.
