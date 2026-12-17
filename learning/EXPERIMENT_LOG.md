# Experiment Log

## EXP-2026-11-04-001 — Continuity product initialization

- **Objective:** verify repository-backed continuity tooling and source
  boundaries.
- **Inputs:** user build package, prior continuity notes, Standing Algebra
  repository, ICG subtree/manuscript snapshot.
- **Method:** standard-library Python validation/tests, link/hash checks,
  bounded context generation, and existing remote formal CI receipts.
- **Expected:** valid source graph, provenance, bounded bundle, truthful
  checkpoint, all local tests pass.
- **Results:** fill from actual execution before checkpoint promotion.
- **Residuals:** standalone ICG/UCK, theorem mapping, remote CI for new workflow.
- **Disposition:** candidate until all local validation outputs are recorded.

## EXP-2026-12-08-001 — Relational mastery module

- **Trigger and provenance:** the user requested an embeddable learning module
  that tracks learner-composed concept relationships, indexes relationship
  success/failure, repairs prerequisite gaps, and replays larger concepts.
- **Prior state:** the repository had graph analysis for declared agent/tool
  reachability and repair/replay utilities for other bounded tasks, but no
  general learner relationship-graph model. Those existing graph and proof
  surfaces are not treated as equivalent to a curriculum graph.
- **Minimal shape and scope:** added the standard-library `relational_mastery`
  package, package-level documentation, root README entry, setuptools package
  inclusion, and focused unit tests. Lesson-plan dependencies are a validated
  DAG; learner graph edits and evidence are retained as ordered histories;
  outcomes are keyed by required relationships, not question identifiers;
  routing chooses the earliest unresolved prerequisite before replaying a
  larger concept.
- **Dependencies and compatibility:** Python 3.10+ and the existing setuptools
  build backend; no runtime third-party dependencies. Additive package only;
  Σᴿ, ICG, and SigmaSolve sources were not changed.
- **Evidence and validation:** 15 focused tests passed; the distributable wheel
  built and included `relational_mastery`. The full suite now passes all 218
  tests, with two optional-tool tests skipped. Release-mode continuity
  validation passes with zero errors and one warning: the
  `continuity_integrity` receipt is pending. The user authorized regenerating
  the hash manifest for the entire current worktree. For the scoped PR, the
  manifest is regenerated against the base plus task changes; Git's
  long-path mode shows the unrelated Lean edit is the only separate worktree
  change. The broken root README link was corrected.
- **Counterexamples and residuals:** dependency and evidence labels are
  supplied by the learning host and can be wrong; mastery thresholds are
  lesson-plan policy, not validated educational measurements. The module does
  not generate exercises, interpret free-form answers, or integrate with a
  live LMS. No educational-efficacy study was performed.
- **Rollback and reopening:** revert only `relational_mastery/`,
  `Tests/test_relational_mastery.py`, the additive README/packaging entries,
  and this experiment entry. Reopen when a real learning-system adapter,
  evidence-mapping protocol, or learner outcome study is available.
- **Disposition:** local prototype candidate; no checkpoint promotion. The PR
  manifest must reflect the task-only commit, excluding the unrelated Lean
  edit.
