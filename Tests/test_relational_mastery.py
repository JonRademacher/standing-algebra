import unittest

from relational_mastery import (
    Concept,
    LessonPlan,
    MasteryCriteria,
    MasteryError,
    MasteryState,
    Outcome,
    RelationalMastery,
    Relationship,
    RelationshipRequirement,
    StepKind,
)


def sample_plan():
    return LessonPlan(
        concepts=(
            Concept("part", "Part"),
            Concept("whole", "Whole"),
            Concept("foundation", "Foundation"),
            Concept("bridge", "Bridge", ("foundation",)),
            Concept("target", "Target", ("bridge",)),
        ),
        requirements=(
            RelationshipRequirement(
                "foundation",
                Relationship("foundation-link", "part", "belongs_to", "whole"),
                MasteryCriteria(min_successes=2, min_contexts=2),
            ),
            RelationshipRequirement(
                "bridge",
                Relationship("bridge-link", "foundation", "preserves", "bridge"),
            ),
            RelationshipRequirement(
                "target",
                Relationship("target-link", "bridge", "supports", "target"),
            ),
        ),
    )


class RelationalMasteryTests(unittest.TestCase):
    def setUp(self):
        self.engine = RelationalMastery(sample_plan())

    def test_dependency_gaps_are_routed_before_target(self):
        step = self.engine.next_step("target")
        self.assertEqual(step.concept_id, "foundation")
        self.assertEqual(step.kind, StepKind.COMPOSE)

        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        self.engine.record_evidence(
            "foundation-link", Outcome.FAILURE, "diagram"
        )
        step = self.engine.next_step("target")
        self.assertEqual(step.concept_id, "foundation")
        self.assertEqual(step.kind, StepKind.REPAIR)

    def test_mastery_requires_composed_edge_and_distinct_context_successes(self):
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        self.engine.record_evidence("foundation-link", "success", "visual")
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.DEVELOPING
        )
        self.engine.record_evidence("foundation-link", "success", "visual")
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.DEVELOPING
        )
        self.engine.record_evidence("foundation-link", "success", "scenario")
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.MASTERED
        )

    def test_failure_resets_mastery_streak_and_routes_repair(self):
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        for context in ("visual", "scenario"):
            self.engine.record_evidence("foundation-link", "success", context)
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.MASTERED
        )

        self.engine.record_evidence("foundation-link", "failure", "transfer")
        entry = self.engine.relation_index()[0]
        self.assertEqual(entry.state, MasteryState.STRUGGLING)
        self.assertEqual(entry.success_count, 2)
        self.assertEqual(entry.failure_count, 1)
        self.assertEqual(self.engine.next_step("target").kind, StepKind.REPAIR)

        self.engine.record_evidence("foundation-link", "success", "repaired")
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.DEVELOPING
        )
        self.assertEqual(self.engine.next_step("target").kind, StepKind.REPLAY)

    def test_graph_revision_and_removal_preserve_history(self):
        self.engine.compose_relation("edge", "part", "causes", "whole")
        self.engine.compose_relation("edge", "part", "belongs_to", "whole")
        self.engine.remove_relation("edge")

        self.assertEqual(
            [event.action for event in self.engine.graph_history],
            ["compose", "revise", "remove"],
        )
        self.assertEqual(self.engine.learner_graph, ())
        self.assertEqual(self.engine.next_step("target").kind, StepKind.COMPOSE)

    def test_unrelated_user_edges_do_not_satisfy_curriculum_relationship(self):
        self.engine.compose_relation("extra", "part", "causes", "whole")
        self.engine.record_evidence("foundation-link", "success", "visual")

        entry = self.engine.relation_index()[0]
        self.assertFalse(entry.composed)
        self.assertNotEqual(entry.state, MasteryState.MASTERED)
        self.assertEqual(self.engine.next_step("target").kind, StepKind.COMPOSE)

    def test_graph_correction_requires_fresh_relationship_evidence(self):
        for context in ("visual", "scenario"):
            self.engine.record_evidence("foundation-link", "success", context)
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.DEVELOPING
        )

        for context in ("corrected-visual", "corrected-scenario"):
            self.engine.record_evidence("foundation-link", "success", context)
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.MASTERED
        )

        self.engine.remove_relation("learner-foundation")
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        self.assertEqual(
            self.engine.relation_index()[0].state, MasteryState.DEVELOPING
        )

    def test_failure_evidence_is_keyed_by_relationship_not_question(self):
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        event = self.engine.record_evidence(
            "foundation-link",
            Outcome.FAILURE,
            context_id="worked-example",
            evidence_ref="assessment-run-17",
        )

        self.assertEqual(event.relationship_id, "foundation-link")
        self.assertFalse(hasattr(event, "question_id"))

    def test_lesson_completion_requires_target_and_all_prerequisites(self):
        for relation_id, edge_id, source, kind, target in (
            ("foundation-link", "f", "part", "belongs_to", "whole"),
            ("bridge-link", "b", "foundation", "preserves", "bridge"),
            ("target-link", "t", "bridge", "supports", "target"),
        ):
            self.engine.compose_relation(edge_id, source, kind, target)
            for context in ("diagram", "scenario"):
                self.engine.record_evidence(relation_id, "success", context)

        progress = self.engine.progress("target")
        self.assertTrue(progress.complete)
        self.assertEqual(progress.dependency_order, ("foundation", "bridge", "target"))
        self.assertEqual(progress.mastered_relationships, 3)

    def test_snapshot_round_trip_preserves_graph_and_evidence_history(self):
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        self.engine.record_evidence("foundation-link", "failure", "diagram")
        restored = RelationalMastery.from_json(self.engine.to_json())

        self.assertEqual(restored.to_dict(), self.engine.to_dict())
        self.assertEqual(restored.next_step("target").kind, StepKind.REPAIR)

    def test_unknown_evidence_relationship_is_rejected(self):
        with self.assertRaises(MasteryError):
            self.engine.record_evidence("missing", Outcome.SUCCESS, "context")

    def test_dependency_cycles_are_rejected(self):
        with self.assertRaises(MasteryError):
            LessonPlan(
                concepts=(
                    Concept("a", "A", ("b",)),
                    Concept("b", "B", ("a",)),
                ),
                requirements=(),
            )

    def test_unknown_snapshot_version_is_rejected(self):
        snapshot = self.engine.to_dict()
        snapshot["schema_version"] = 2
        with self.assertRaises(MasteryError):
            RelationalMastery.from_dict(snapshot)

    def test_target_without_relationship_requirements_is_rejected(self):
        plan = LessonPlan((Concept("target", "Target"),), ())
        engine = RelationalMastery(plan)
        with self.assertRaises(MasteryError):
            engine.progress("target")

    def test_invalid_graph_history_is_rejected(self):
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        snapshot = self.engine.to_dict()
        snapshot["graph_history"][0]["action"] = "revise"
        with self.assertRaises(MasteryError):
            RelationalMastery.from_dict(snapshot)

    def test_snapshot_rejects_unknown_graph_concepts(self):
        self.engine.compose_relation(
            "learner-foundation", "part", "belongs_to", "whole"
        )
        snapshot = self.engine.to_dict()
        snapshot["graph_history"][0]["relationship"]["target"] = "missing"
        with self.assertRaises(MasteryError):
            RelationalMastery.from_dict(snapshot)


if __name__ == "__main__":
    unittest.main()
