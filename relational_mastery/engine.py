"""Embeddable, evidence-indexed relationship learning engine."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping


class MasteryError(ValueError):
    """Raised when a curriculum, learner graph, or evidence record is invalid."""


def _require_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MasteryError(f"{field} must be a non-empty string")
    return value.strip()


@dataclass(frozen=True)
class Concept:
    id: str
    label: str
    prerequisites: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _require_text(self.id, "concept id"))
        object.__setattr__(self, "label", _require_text(self.label, "concept label"))
        prerequisites = tuple(
            _require_text(item, "prerequisite id") for item in self.prerequisites
        )
        if len(set(prerequisites)) != len(prerequisites):
            raise MasteryError(f"concept {self.id!r} repeats a prerequisite")
        object.__setattr__(self, "prerequisites", prerequisites)


@dataclass(frozen=True)
class Relationship:
    id: str
    source: str
    kind: str
    target: str

    def __post_init__(self) -> None:
        for field in ("id", "source", "kind", "target"):
            object.__setattr__(
                self, field, _require_text(getattr(self, field), f"relationship {field}")
            )

    @property
    def signature(self) -> tuple[str, str, str]:
        return (self.source, self.kind, self.target)


@dataclass(frozen=True)
class MasteryCriteria:
    min_successes: int = 2
    min_contexts: int = 2

    def __post_init__(self) -> None:
        if type(self.min_successes) is not int or self.min_successes < 1:
            raise MasteryError("min_successes must be a positive integer")
        if type(self.min_contexts) is not int or self.min_contexts < 1:
            raise MasteryError("min_contexts must be a positive integer")
        if self.min_contexts > self.min_successes:
            raise MasteryError("min_contexts cannot exceed min_successes")


@dataclass(frozen=True)
class RelationshipRequirement:
    owner: str
    relationship: Relationship
    criteria: MasteryCriteria = MasteryCriteria()

    def __post_init__(self) -> None:
        object.__setattr__(self, "owner", _require_text(self.owner, "owner concept id"))
        if not isinstance(self.relationship, Relationship):
            raise MasteryError("relationship requirement needs a Relationship")
        if not isinstance(self.criteria, MasteryCriteria):
            raise MasteryError("relationship requirement needs MasteryCriteria")


@dataclass(frozen=True)
class LessonPlan:
    concepts: tuple[Concept, ...]
    requirements: tuple[RelationshipRequirement, ...]

    def __post_init__(self) -> None:
        concepts = tuple(self.concepts)
        requirements = tuple(self.requirements)
        if not concepts:
            raise MasteryError("lesson plan must contain at least one concept")
        if any(not isinstance(item, Concept) for item in concepts):
            raise MasteryError("lesson plan concepts must be Concept values")
        if any(not isinstance(item, RelationshipRequirement) for item in requirements):
            raise MasteryError("lesson plan requirements must be RelationshipRequirement values")
        object.__setattr__(self, "concepts", concepts)
        object.__setattr__(self, "requirements", requirements)

        concept_map = {concept.id: concept for concept in concepts}
        if len(concept_map) != len(concepts):
            raise MasteryError("lesson plan has duplicate concept ids")
        requirement_ids: set[str] = set()
        signatures: set[tuple[str, str, str]] = set()
        for concept in concepts:
            for prerequisite in concept.prerequisites:
                if prerequisite not in concept_map:
                    raise MasteryError(
                        f"concept {concept.id!r} has unknown prerequisite {prerequisite!r}"
                    )
                if prerequisite == concept.id:
                    raise MasteryError(f"concept {concept.id!r} cannot depend on itself")
        for requirement in requirements:
            relation = requirement.relationship
            if requirement.owner not in concept_map:
                raise MasteryError(f"unknown requirement owner {requirement.owner!r}")
            if relation.source not in concept_map or relation.target not in concept_map:
                raise MasteryError(
                    f"relationship {relation.id!r} references an unknown concept"
                )
            if relation.id in requirement_ids:
                raise MasteryError(f"duplicate relationship requirement id {relation.id!r}")
            if relation.signature in signatures:
                raise MasteryError(
                    f"duplicate required relationship signature {relation.signature!r}"
                )
            requirement_ids.add(relation.id)
            signatures.add(relation.signature)
        self._validate_acyclic(concept_map)

    @staticmethod
    def _validate_acyclic(concepts: Mapping[str, Concept]) -> None:
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(concept_id: str) -> None:
            if concept_id in visiting:
                raise MasteryError(f"curriculum dependency cycle includes {concept_id!r}")
            if concept_id in visited:
                return
            visiting.add(concept_id)
            for prerequisite in concepts[concept_id].prerequisites:
                visit(prerequisite)
            visiting.remove(concept_id)
            visited.add(concept_id)

        for concept_id in sorted(concepts):
            visit(concept_id)

    @property
    def concept_map(self) -> dict[str, Concept]:
        return {concept.id: concept for concept in self.concepts}

    @property
    def requirement_map(self) -> dict[str, RelationshipRequirement]:
        return {requirement.relationship.id: requirement for requirement in self.requirements}

    def dependency_order(self, target: str) -> tuple[str, ...]:
        concepts = self.concept_map
        if target not in concepts:
            raise MasteryError(f"unknown target concept {target!r}")
        ordered: list[str] = []
        seen: set[str] = set()

        def visit(concept_id: str) -> None:
            if concept_id in seen:
                return
            seen.add(concept_id)
            for prerequisite in sorted(concepts[concept_id].prerequisites):
                visit(prerequisite)
            ordered.append(concept_id)

        visit(target)
        return tuple(ordered)


class Outcome(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"


class MasteryState(str, Enum):
    UNTESTED = "untested"
    STRUGGLING = "struggling"
    DEVELOPING = "developing"
    MASTERED = "mastered"


class StepKind(str, Enum):
    COMPOSE = "compose"
    REPAIR = "repair"
    REPLAY = "replay"


@dataclass(frozen=True)
class GraphEvent:
    sequence: int
    action: str
    edge_id: str
    relationship: Relationship
    previous: Relationship | None = None


@dataclass(frozen=True)
class EvidenceEvent:
    sequence: int
    relationship_id: str
    outcome: Outcome
    context_id: str
    evidence_ref: str | None = None


@dataclass(frozen=True)
class RelationIndexEntry:
    requirement: RelationshipRequirement
    state: MasteryState
    composed: bool
    success_count: int
    failure_count: int
    success_streak: int
    contexts_in_streak: tuple[str, ...]
    last_outcome: Outcome | None


@dataclass(frozen=True)
class MasteryStep:
    kind: StepKind
    concept_id: str
    relationship: Relationship
    reason: str


@dataclass(frozen=True)
class LessonProgress:
    target: str
    complete: bool
    dependency_order: tuple[str, ...]
    mastered_relationships: int
    required_relationships: int


class RelationalMastery:
    """Track learner-composed edges and route practice through unmet prerequisites.

    The engine stores relationship-level evidence, not question text or question IDs.
    """

    SCHEMA_VERSION = 1

    def __init__(self, lesson_plan: LessonPlan):
        if not isinstance(lesson_plan, LessonPlan):
            raise MasteryError("lesson_plan must be a LessonPlan")
        self.lesson_plan = lesson_plan
        self._graph_history: list[GraphEvent] = []
        self._evidence_history: list[EvidenceEvent] = []
        self._sequence = 0

    @property
    def graph_history(self) -> tuple[GraphEvent, ...]:
        return tuple(self._graph_history)

    @property
    def evidence_history(self) -> tuple[EvidenceEvent, ...]:
        return tuple(self._evidence_history)

    @property
    def learner_graph(self) -> tuple[tuple[str, Relationship], ...]:
        edges: dict[str, Relationship] = {}
        for event in self._graph_history:
            if event.edge_id != event.relationship.id:
                raise MasteryError("corrupt graph history: edge id does not match relationship id")
            if event.action in ("compose", "revise"):
                if event.action == "compose":
                    if event.edge_id in edges or event.previous is not None:
                        raise MasteryError("corrupt graph history: invalid compose event")
                else:
                    if event.previous is None or edges.get(event.edge_id) != event.previous:
                        raise MasteryError("corrupt graph history: revision base does not match")
                edges[event.edge_id] = event.relationship
            elif event.action == "remove":
                if event.previous is not None or edges.get(event.edge_id) != event.relationship:
                    raise MasteryError("corrupt graph history: removed edge does not match")
                del edges[event.edge_id]
            else:
                raise MasteryError(f"unknown graph action {event.action!r}")
        return tuple(sorted(edges.items()))

    def compose_relation(
        self, edge_id: str, source: str, kind: str, target: str
    ) -> bool:
        edge_id = _require_text(edge_id, "edge id")
        relationship = Relationship(edge_id, source, kind, target)
        concepts = self.lesson_plan.concept_map
        if relationship.source not in concepts or relationship.target not in concepts:
            raise MasteryError("learner relationship references an unknown concept")
        current = dict(self.learner_graph)
        previous = current.get(edge_id)
        if previous == relationship:
            return False
        self._sequence += 1
        action = "revise" if previous is not None else "compose"
        self._graph_history.append(
            GraphEvent(self._sequence, action, edge_id, relationship, previous)
        )
        return True

    def remove_relation(self, edge_id: str) -> bool:
        edge_id = _require_text(edge_id, "edge id")
        current = dict(self.learner_graph)
        relationship = current.get(edge_id)
        if relationship is None:
            return False
        self._sequence += 1
        self._graph_history.append(
            GraphEvent(self._sequence, "remove", edge_id, relationship)
        )
        return True

    def record_evidence(
        self,
        relationship_id: str,
        outcome: Outcome | str,
        context_id: str,
        evidence_ref: str | None = None,
    ) -> EvidenceEvent:
        relationship_id = _require_text(relationship_id, "relationship id")
        if relationship_id not in self.lesson_plan.requirement_map:
            raise MasteryError(f"unknown required relationship {relationship_id!r}")
        context_id = _require_text(context_id, "context id")
        if evidence_ref is not None:
            evidence_ref = _require_text(evidence_ref, "evidence reference")
        try:
            parsed_outcome = Outcome(outcome)
        except ValueError as exc:
            raise MasteryError(f"unsupported outcome {outcome!r}") from exc
        self._sequence += 1
        event = EvidenceEvent(
            self._sequence, relationship_id, parsed_outcome, context_id, evidence_ref
        )
        self._evidence_history.append(event)
        return event

    def relation_index(self) -> tuple[RelationIndexEntry, ...]:
        self.learner_graph
        timeline = sorted(
            (*self._graph_history, *self._evidence_history),
            key=lambda event: event.sequence,
        )
        entries: list[RelationIndexEntry] = []
        for requirement in self.lesson_plan.requirements:
            relation = requirement.relationship
            edges: dict[str, Relationship] = {}
            composed = False
            streak: list[EvidenceEvent] = []
            successes = 0
            failures = 0
            last_outcome = None
            for event in timeline:
                if isinstance(event, GraphEvent):
                    was_composed = any(
                        edge.signature == relation.signature for edge in edges.values()
                    )
                    if event.action in ("compose", "revise"):
                        edges[event.edge_id] = event.relationship
                    else:
                        del edges[event.edge_id]
                    composed = any(
                        edge.signature == relation.signature for edge in edges.values()
                    )
                    if composed != was_composed:
                        streak = []
                elif event.relationship_id == relation.id:
                    last_outcome = event.outcome
                    if event.outcome == Outcome.FAILURE:
                        failures += 1
                        streak = []
                    else:
                        successes += 1
                        if composed:
                            streak.append(event)
                        else:
                            streak = []
            contexts = tuple(sorted({event.context_id for event in streak}))
            criteria = requirement.criteria
            mastered = (
                composed
                and len(streak) >= criteria.min_successes
                and len(contexts) >= criteria.min_contexts
            )
            if successes + failures == 0:
                state = MasteryState.UNTESTED
            elif last_outcome == Outcome.FAILURE:
                state = MasteryState.STRUGGLING
            elif mastered:
                state = MasteryState.MASTERED
            else:
                state = MasteryState.DEVELOPING
            entries.append(
                RelationIndexEntry(
                    requirement=requirement,
                    state=state,
                    composed=composed,
                    success_count=successes,
                    failure_count=failures,
                    success_streak=len(streak),
                    contexts_in_streak=contexts,
                    last_outcome=last_outcome,
                )
            )
        return tuple(entries)

    def repair_candidates(self, target: str) -> tuple[MasteryStep, ...]:
        dependency_order = self.lesson_plan.dependency_order(target)
        if not any(
            requirement.owner == target
            for requirement in self.lesson_plan.requirements
        ):
            raise MasteryError(
                f"target concept {target!r} has no lesson relationship requirements"
            )
        index = {entry.requirement.relationship.id: entry for entry in self.relation_index()}
        candidates: list[MasteryStep] = []
        for concept_id in dependency_order:
            requirements = sorted(
                (
                    requirement
                    for requirement in self.lesson_plan.requirements
                    if requirement.owner == concept_id
                ),
                key=lambda requirement: requirement.relationship.id,
            )
            for requirement in requirements:
                entry = index[requirement.relationship.id]
                if entry.state == MasteryState.MASTERED:
                    continue
                if not entry.composed:
                    kind = StepKind.COMPOSE
                    reason = "Required relationship is absent from the learner-composed graph."
                elif entry.last_outcome == Outcome.FAILURE:
                    kind = StepKind.REPAIR
                    reason = "Latest evidence indicates this relationship needs repair."
                else:
                    kind = StepKind.REPLAY
                    reason = "Relationship needs another probe or a distinct transfer context."
                candidates.append(
                    MasteryStep(kind, concept_id, requirement.relationship, reason)
                )
        return tuple(candidates)

    def next_step(self, target: str) -> MasteryStep | None:
        candidates = self.repair_candidates(target)
        return candidates[0] if candidates else None

    def progress(self, target: str) -> LessonProgress:
        dependency_order = self.lesson_plan.dependency_order(target)
        if not any(
            requirement.owner == target
            for requirement in self.lesson_plan.requirements
        ):
            raise MasteryError(
                f"target concept {target!r} has no lesson relationship requirements"
            )
        required_ids = {
            requirement.relationship.id
            for requirement in self.lesson_plan.requirements
            if requirement.owner in dependency_order
        }
        entries = {
            entry.requirement.relationship.id: entry for entry in self.relation_index()
        }
        mastered = sum(
            entries[relationship_id].state == MasteryState.MASTERED
            for relationship_id in required_ids
        )
        return LessonProgress(
            target=target,
            complete=mastered == len(required_ids),
            dependency_order=dependency_order,
            mastered_relationships=mastered,
            required_relationships=len(required_ids),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.SCHEMA_VERSION,
            "lesson_plan": {
                "concepts": [
                    {
                        "id": concept.id,
                        "label": concept.label,
                        "prerequisites": list(concept.prerequisites),
                    }
                    for concept in self.lesson_plan.concepts
                ],
                "requirements": [
                    {
                        "owner": requirement.owner,
                        "relationship": self._relationship_dict(
                            requirement.relationship
                        ),
                        "criteria": {
                            "min_successes": requirement.criteria.min_successes,
                            "min_contexts": requirement.criteria.min_contexts,
                        },
                    }
                    for requirement in self.lesson_plan.requirements
                ],
            },
            "graph_history": [
                {
                    "sequence": event.sequence,
                    "action": event.action,
                    "edge_id": event.edge_id,
                    "relationship": self._relationship_dict(event.relationship),
                    "previous": (
                        self._relationship_dict(event.previous)
                        if event.previous is not None
                        else None
                    ),
                }
                for event in self._graph_history
            ],
            "evidence_history": [
                {
                    "sequence": event.sequence,
                    "relationship_id": event.relationship_id,
                    "outcome": event.outcome.value,
                    "context_id": event.context_id,
                    "evidence_ref": event.evidence_ref,
                }
                for event in self._evidence_history
            ],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, value: str) -> RelationalMastery:
        decoded = json.loads(value)
        if not isinstance(decoded, Mapping):
            raise MasteryError("snapshot root must be an object")
        return cls.from_dict(decoded)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RelationalMastery:
        if not isinstance(data, Mapping):
            raise MasteryError("snapshot must be an object")
        schema_version = data.get("schema_version")
        if type(schema_version) is not int or schema_version != cls.SCHEMA_VERSION:
            raise MasteryError("unsupported snapshot schema_version")
        plan_data = data.get("lesson_plan")
        if not isinstance(plan_data, Mapping):
            raise MasteryError("snapshot lesson_plan must be an object")
        concepts_data = plan_data.get("concepts")
        requirements_data = plan_data.get("requirements")
        if not isinstance(concepts_data, list) or not isinstance(requirements_data, list):
            raise MasteryError("snapshot lesson plan requires concept and requirement lists")
        concepts = tuple(
            Concept(
                id=item["id"],
                label=item["label"],
                prerequisites=tuple(item.get("prerequisites", ())),
            )
            for item in concepts_data
            if isinstance(item, Mapping)
        )
        if len(concepts) != len(concepts_data):
            raise MasteryError("snapshot contains an invalid concept")
        requirements: list[RelationshipRequirement] = []
        for item in requirements_data:
            if not isinstance(item, Mapping):
                raise MasteryError("snapshot contains an invalid requirement")
            criteria_data = item.get("criteria")
            if not isinstance(criteria_data, Mapping):
                raise MasteryError("snapshot requirement criteria must be an object")
            requirements.append(
                RelationshipRequirement(
                    owner=item["owner"],
                    relationship=cls._relationship_from_dict(item["relationship"]),
                    criteria=MasteryCriteria(
                        min_successes=criteria_data["min_successes"],
                        min_contexts=criteria_data["min_contexts"],
                    ),
                )
            )
        engine = cls(LessonPlan(concepts, tuple(requirements)))
        graph_data = data.get("graph_history")
        evidence_data = data.get("evidence_history")
        if not isinstance(graph_data, list) or not isinstance(evidence_data, list):
            raise MasteryError("snapshot histories must be lists")
        for item in graph_data:
            if not isinstance(item, Mapping):
                raise MasteryError("snapshot contains an invalid graph event")
            sequence = item["sequence"]
            if type(sequence) is not int or sequence < 1:
                raise MasteryError("snapshot event sequences must be positive integers")
            previous = item.get("previous")
            event = GraphEvent(
                sequence=sequence,
                action=item["action"],
                edge_id=item["edge_id"],
                relationship=cls._relationship_from_dict(item["relationship"]),
                previous=(
                    cls._relationship_from_dict(previous)
                    if previous is not None
                    else None
                ),
            )
            concept_ids = engine.lesson_plan.concept_map
            if (
                event.relationship.source not in concept_ids
                or event.relationship.target not in concept_ids
                or (
                    event.previous is not None
                    and (
                        event.previous.source not in concept_ids
                        or event.previous.target not in concept_ids
                    )
                )
            ):
                raise MasteryError(
                    "snapshot graph event references an unknown concept"
                )
            engine._graph_history.append(event)
        for item in evidence_data:
            if not isinstance(item, Mapping):
                raise MasteryError("snapshot contains an invalid evidence event")
            sequence = item["sequence"]
            if type(sequence) is not int or sequence < 1:
                raise MasteryError("snapshot event sequences must be positive integers")
            try:
                outcome = Outcome(item["outcome"])
            except ValueError as exc:
                raise MasteryError("snapshot contains an unsupported outcome") from exc
            engine._evidence_history.append(
                EvidenceEvent(
                    sequence=sequence,
                    relationship_id=_require_text(
                        item["relationship_id"], "relationship id"
                    ),
                    outcome=outcome,
                    context_id=_require_text(item["context_id"], "context id"),
                    evidence_ref=(
                        _require_text(item["evidence_ref"], "evidence reference")
                        if item.get("evidence_ref") is not None
                        else None
                    ),
                )
            )
        sequences = [
            event.sequence
            for event in (*engine._graph_history, *engine._evidence_history)
        ]
        if len(set(sequences)) != len(sequences):
            raise MasteryError("snapshot event sequence values must be unique")
        engine._graph_history.sort(key=lambda event: event.sequence)
        engine._evidence_history.sort(key=lambda event: event.sequence)
        engine._sequence = max(sequences, default=0)
        engine.learner_graph
        if any(
            event.relationship_id not in engine.lesson_plan.requirement_map
            for event in engine._evidence_history
        ):
            raise MasteryError("snapshot evidence references an unknown requirement")
        return engine

    @staticmethod
    def _relationship_dict(relationship: Relationship) -> dict[str, str]:
        return {
            "id": relationship.id,
            "source": relationship.source,
            "kind": relationship.kind,
            "target": relationship.target,
        }

    @staticmethod
    def _relationship_from_dict(data: Any) -> Relationship:
        if not isinstance(data, Mapping):
            raise MasteryError("snapshot relationship must be an object")
        return Relationship(
            id=data["id"],
            source=data["source"],
            kind=data["kind"],
            target=data["target"],
        )
