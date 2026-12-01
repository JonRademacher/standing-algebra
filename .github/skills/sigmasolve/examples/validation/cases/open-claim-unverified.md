# Result: an open claim, reported without a status it does not have

Summary. This note restates one classical open claim, the Riemann hypothesis, to
show how the collection reports a claim that no checker has decided. No proof is
offered here and none was run, so the terminal state is unverified rather than
proved. The statement is quoted exactly so a reader can see what remains open,
and the note records the command a person would run if a formalization existed.
Nothing below is a result, and verification is not validation.

Reader: a reader who knows what a complex number is.

## Claim (R1)

For every nontrivial zero s of the Riemann zeta function, the real part of s is
one half:

$$ \forall s \in \mathbb{C},\ \zeta(s) = 0 \Rightarrow \operatorname{Re}(s) = \tfrac{1}{2} $$

## Definitions (R2)

- ζ is the Riemann zeta function.
- A nontrivial zero is a zero of ζ with 0 < Re(s) < 1.
- Re(s) is the real part of the complex number s.

## Argument (R3)

1. `[assumption]` The claim is the Riemann hypothesis, quoted as stated above.
2. `[conjecture]` No proof of step 1 is known to the author of this note, and
   none was checked here.

## Status (R4)

Verified: nothing. Assumed: the statement as quoted. Computed: none.
Conjectured: the claim itself. Open: whether it holds.

Terminal state: UNVERIFIED

## Falsifier and scope (R6)

Falsifier: one nontrivial zero whose real part is not one half. Scope: zeros of
ζ only; nothing is claimed about other L-functions or about finite computations
that check zeros in a range.

## Reproduce (R7)

reproduce: not run — unverified

## Overclaim (R9)

No novelty is claimed and no proof is presented. Because no checker ran, the
missing check is the status itself rather than a caveat: verification is not
validation, and here there is neither.
