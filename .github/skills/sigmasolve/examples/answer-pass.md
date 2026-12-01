# Result: adding zero to a natural number

Summary. This note answers one narrow question: does adding zero to a natural
number leave it unchanged? The answer is yes for every natural number, and the
reason is the definition of addition on that type rather than any empirical
test. The claim was checked by the Lean 4 kernel on the exact declaration quoted
below, and the replay command and artifact hash are recorded so another person
can re-run it. Nothing else is claimed: this is a textbook identity, not a new
result, and verification is not validation.

Reader: a reader who knows what a natural number is and has seen a proof
assistant run once.

## Claim (R1)

For every natural number n, adding zero on the right returns n:

$$ \forall n : \mathbb{N},\ n + 0 = n $$

## Definitions (R2)

- ℕ is the type of natural numbers, 0, 1, 2, ...
- `+` is addition on ℕ, defined by recursion on its second argument.
- `n + 0` means n plus the numeral zero.

## Argument (R3)

1. `[def]` Addition on ℕ is defined by `n + 0 = n` and `n + (m + 1) = (n + m) + 1`.
2. `[assumption]` The declaration below is quoted exactly as checked; nothing in
   the statement was weakened.
3. `[verifier: lake env lean Main.lean, accepted]` The kernel accepts the goal by
   computation over the definitional equation in step 1.

```lean
theorem add_zero (n : Nat) : n + 0 = n := rfl
```

## Status (R4)

Verified: the quoted declaration, by a clean Lean 4 replay. Assumed: the
library meaning of `Nat` and `+` as used in step 1. Computed: none.
Conjectured: none. Open: none. In plain words, the identity holds for every
natural number and nothing is left unchecked.

Terminal state: PROVED

## Falsifier and scope (R6)

Falsifier: a natural number n for which `n + 0` is not n. Scope: natural numbers
under this definition of addition; the claim does not cover integers, reals, or
any other type.

## Reproduce (R7)

Reproduce: `lake env lean Main.lean` with Lean 4 and the declaration above; the
artifact hash is recorded in the receipt below.

## Overclaim (R9)

Kernel acceptance confirms the encoded statement only. It is not novelty, not
peer review, and not real-world validation.

## Gate receipt

```
R-GATE: PASS
terminal_state: PROVED
R1 pass · R2 pass · R3 pass · R4 pass · R5 pass · R6 pass · R7 pass · R8 pass · R9 pass
reproduce: lake env lean Main.lean
artifact_sha256: 9f2c1d0b7a4e6f8c3b5d2a1904e7c6b8d1f3a5c7e9b0d2f4a6c8e0b1d3f5a7c9
reader: reader who knows what a natural number is
```
