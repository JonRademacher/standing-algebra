# SigmaSolve protocol — contracts, records, and receipts

This is the optional deep protocol behind `SKILL.md`. It mirrors the executable
`sigmasolve` package in this repository so a host that has the code can run the
loop instead of only describing it. A host without the code can still follow the
schemas by hand.

## 1. Problem contract

```json
{
  "id": "example-001",
  "theorem_name": "add_zero",
  "declaration": "theorem add_zero (n : Nat) : n + 0 = n",
  "imports": [],
  "context": "Natural-number addition.",
  "repository_root": null,
  "budget": {
    "max_rounds": 3,
    "branches_per_round": 4,
    "verifier_timeout_seconds": 60,
    "max_candidates": 24
  },
  "evidence": {
    "require_clean_replay": true,
    "forbid_tokens": ["sorry", "admit", "axiom", "unsafe", "set_option pp.universes false in"]
  },
  "metadata": {}
}
```

Rules:

- `declaration` is quoted exactly. The solver appends the candidate proof; it
  never rewrites the statement.
- `imports` are the declared environment. Missing imports are a
  `PREMISE_MISSING` finding, not a reason to weaken the claim.
- `evidence.forbid_tokens` is enforced before any checker runs.
- `budget` bounds search; exhaustion is `SEARCH_BUDGET_EXHAUSTED`, not failure
  of the theorem.

## 2. Candidate and verification records

A candidate is `{proof, strategy, parent_ids, round_index, id, created_at,
score_hint}`. A verification result records `{accepted, status, command,
return_code, stdout, stderr, duration_seconds, workspace, source_file,
diagnostics, rejected_tokens}`.

A candidate record pairs the candidate with its verification, a classification
label, an optional elimination witness, and the conditions under which it may
reopen. Selection may schedule a branch; only an evidence-bearing witness
eliminates one.

## 3. Failure classification

| Label | Meaning | Reopening conditions |
|---|---|---|
| `unsafe_escape` | forbidden token or hidden assumption | replace the escape with a kernel-checkable derivation |
| `missing_premise` | unknown identifier or absent lemma | retrieve or prove the missing declaration |
| `type_mismatch` | localized term does not have the expected type | repair the term, inspect coercions |
| `unsolved_goals` | residual goals remain | target the goals, add an auxiliary lemma |
| `instance_missing` | typeclass synthesis failed | supply or import the instance |
| `timeout` | verifier exceeded budget | increase timeout, simplify, add lemmas |
| `verifier_unavailable` | no checker on PATH | install/expose Lean, Coq, or Z3 |
| `verifier_rejection` | other rejection | try a different architecture, read diagnostics |

A failure is evidence about the candidate, not about the theorem.

## 4. Result bundle

```
run/
  problem.json            exact contract
  environment.json        python/platform/timestamp
  candidate-ledger.jsonl  append-only candidate records
  clean-replay.json       accepted candidate re-run in a clean workspace
  proof.lean.txt          accepted proof, verbatim
  result.json             terminal state + summary
  MANIFEST.sha256         hash of every artifact
```

## 5. Command mapping (repository package)

Run from the `SigmaSolve/` package directory:

```bash
# orchestration without Lean (never supports a public proof claim)
sigmasolve solve examples/mock_success.json --agent mock --no-verify

# verified solve
sigmasolve solve examples/nat_add_zero.json --agent mock

# structured methodology control plane
sigmasolve methodology-review examples/methodology_rh.json --output methodology-result.json

# atomic claim ledger
sigmasolve atomic-solve claims.json --target C007

# research backends (evidence generators, not universal proofs)
sigmasolve research symbolic "expand((x + 1)**5)"
sigmasolve research z3 examples/z3_counterexample.smt2
sigmasolve research zeta-scan 0 --end 100 --steps 100
```

`--no-verify` is an orchestration test only. Any claim produced under it is
`UNVERIFIED`.

## 6. Adapting to non-Lean domains

- **Coq / Isabelle:** the same contract and record shape; replace the verifier
  command and the forbidden-token list.
- **Z3 / SMT:** a `sat`/`unsat` result is a decision about the encoded formula,
  not a proof of the source claim; record the encoding as an assumption.
- **Numerics:** an interval or exact-arithmetic certificate is evidence for the
  tested range only. A finite scan never discharges a universal quantifier.
- **Symbolic engines:** a simplification is a computation; it becomes a proof
  only when the equality and its domain are formally justified.

## 7. Epistemic labels

Keep these distinct and never promote one into another by summary:

observation · participant statement · source claim · inference · reconstruction
· hypothesis · analogy · prediction · formal claim · computational verification ·
independent reproduction · external validation · canonical state · unresolved.

## 8. Relationship to the control plane

GEGA generates and localizes candidate structure. MSI-UCK gates promotion.
OCEL preserves `UNDERSTOOD != PLANNED != ATTEMPTED != EXECUTED !=
TERMINAL-STATE-VERIFIED`. CCAR keeps epistemic type. None of these certifies
mathematical truth; that remains the checker's job, and R-GATE renders the
result without distortion.
