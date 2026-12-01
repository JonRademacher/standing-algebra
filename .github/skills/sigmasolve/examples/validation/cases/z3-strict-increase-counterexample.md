# Result: the strict-increase reading of admissibility is false

Summary. A natural strengthening of the repository's admissibility axiom would
say that admissible operations strictly increase standing rather than only
preserving it. This note reports that the strengthening is false in the encoded
theory, and says why: ALRP permits an admissible operation to leave standing
exactly where it was. Z3 5.4.1 was asked for an interpretation that satisfies
the axiom and the negation of the strengthening, and returned a model, which is
the witness below. The claim under test is therefore refuted inside the
encoding; nothing is said about the manuscript, and verification is not
validation.

Reader: a reader who knows what a model of a first-order formula is.

## Claim under test (R1)

For every operation F and every agent a, if F is admissible then applying F
increases the standing of a strictly:

$$ \forall F : Operation,\ \forall a : Agent,\ \mathrm{Admissible}(F) \Rightarrow \sigma(\mathrm{Apply}(F,a)) > \sigma(a) $$

## Definitions (R2)

- `sigma : Agent → Int` is standing; `Apply : Operation × Agent → Agent` applies
  an operation to an agent.
- `Admissible` is an uninterpreted predicate on operations.
- ALRP, the one axiom used here, says `sigma(Apply(F,a)) ≥ sigma(a)` for every
  admissible F.

## Argument (R3)

1. `[assumption]` ALRP is transcribed from `Z3 SMT-LIB/StandingAlgebraCoreSMTLIB.smt2`.
2. `[verifier: z3 -smt2 strict_increase_counterexample.smt2, sat]` Z3 reports
   `sat` and returns the model recorded in the receipt.
3. `[computation]` In that model every operation is admissible and every agent
   has standing 0, so for F0 = Operation!val!0 and A0 = Agent!val!0 the value
   `sigma(Apply(F0,A0))` is 0, equal to `sigma(A0)`, and the strict inequality
   in the claim fails.

## Status (R4)

Verified: the counterexample, by Z3 5.4.1 returning `sat` with a model. Assumed:
ALRP and the encoding. Computed: the standing values in the model. Conjectured:
none. Open: none for the encoded claim; the manuscript is not assessed.

Terminal state: COUNTEREXAMPLE_FOUND

## Witness and scope (R6)

The falsifying assignment is the model in the receipt: standing is 0 for every
agent, every operation is admissible, and `Apply` returns one fixed agent, so an
admissible operation leaves standing where it was instead of raising it. ALRP
still holds there, which is why the strict reading fails on a theory that
satisfies the axiom. Scope: the encoded theory; the strict reading is not
refuted for theories that additionally require strict increase.

## Reproduce (R7)

Reproduce: `z3 -smt2 strict_increase_counterexample.smt2` with Z3 5.4.1; the file hash and the model are recorded in the appended gate receipt.

## Overclaim (R9)

A model of the negated claim refutes that claim inside the encoding. It is not a
statement about the manuscript, and verification is not validation.
