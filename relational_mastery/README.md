# Relational Mastery

Relational Mastery is a standard-library Python module for learning systems
that want to track how a learner connects concepts, not just which items they
answered correctly. It keeps a curriculum prerequisite DAG, a history of
learner-composed relationship edges, and success/failure evidence indexed by
the curriculum relationships those interactions probe.

The module is an adaptive routing component, not a content generator or a
measurement oracle. The host learning system supplies lesson requirements,
asks the learner to compose or revise graph edges, selects a suitable exercise
for the requested relationship, and submits an outcome with its context.
Question text and question IDs are deliberately absent from the evidence API.
Raw learner answers are not stored.

## Example

```python
from relational_mastery import (
    Concept,
    LessonPlan,
    MasteryCriteria,
    Outcome,
    RelationalMastery,
    Relationship,
    RelationshipRequirement,
)

plan = LessonPlan(
    concepts=(
        Concept("numerator", "Numerator"),
        Concept("denominator", "Denominator"),
        Concept("fractions", "Fractions", ("numerator", "denominator")),
        Concept("common-denominator", "Common denominator", ("fractions",)),
        Concept("addition", "Fraction addition", ("common-denominator",)),
    ),
    requirements=(
        RelationshipRequirement(
            owner="fractions",
            relationship=Relationship(
                "part-whole", "numerator", "counts_parts_in", "fractions"
            ),
            criteria=MasteryCriteria(min_successes=2, min_contexts=2),
        ),
        RelationshipRequirement(
            owner="common-denominator",
            relationship=Relationship(
                "equivalent-fractions",
                "fractions",
                "can_be_rewritten_with",
                "common-denominator",
            ),
        ),
        RelationshipRequirement(
            owner="addition",
            relationship=Relationship(
                "addition-rule",
                "common-denominator",
                "enables",
                "addition",
            ),
        ),
    ),
)
engine = RelationalMastery(plan)

# The integration asks the learner to compose an edge, then probes that
# relationship in varied contexts without retaining the answer or question.
step = engine.next_step("addition")
engine.compose_relation("learner-edge-1", "numerator", "counts_parts_in", "fractions")
engine.record_evidence("part-whole", Outcome.SUCCESS, context_id="visual-model")
engine.record_evidence("part-whole", Outcome.SUCCESS, context_id="word-problem")

print(engine.next_step("addition"))
print(engine.progress("addition"))
snapshot = engine.to_json()  # persist this through the host application's store
```

## Routing behavior

- Prerequisite concepts are visited before their dependent concepts.
- A required relationship missing from the learner graph yields `compose`,
  even if an earlier probe failed; once composed, a latest failure yields
  `repair`.
- Otherwise, an unmet relationship yields `replay`; the host should vary the
  representation or context rather than repeat the same item.
- Mastery requires the learner-composed edge plus the lesson plan's required
  number of successful probes in distinct contexts. A failure resets the
  success streak; removing or revising the required edge also resets it.
- `repair_candidates()` preserves the other unresolved relationships instead
  of hiding them behind one selected route. `progress()` reports whether all
  requirements in the target's prerequisite closure are met.

This is a configurable evidence rule, not a universal definition of
understanding. A lesson author must choose appropriate relationship
requirements, context labels, and thresholds. An unmodeled prerequisite can
misroute practice; learner graphs can be incomplete or incorrect; and success
labels supplied by an integration can be noisy. Do not interpret the index as
a diagnosis or as a claim about a learner's internal state.

The module is in-memory by default and exposes versioned JSON snapshots for
host-managed persistence. The host remains responsible for authorization,
privacy, content generation, assessment quality, retention, and access control.

## Tests

```text
python -m unittest discover -s Tests -p test_relational_mastery.py -v
```

This repository implementation is a local prototype. Unit tests validate the
encoded routing and evidence rules; they do not establish learning efficacy or
educational validity.

The host should create one engine per learner and persist each versioned
snapshot with its own learner authorization and retention policy. Do not merge
learner snapshots without an explicit conflict-resolution policy.
