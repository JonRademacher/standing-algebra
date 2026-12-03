"""Deterministic, local-first analysis of multi-agent workflow exposure.

The ICG-inspired finite closure computes potential capabilities reachable through
agent invocation edges. Σᴿ policy decisions are delegated to the repository's
existing ``standing_policy`` implementation. This is an operational model, not a
Lean proof or a claim that the declared signals capture real-world impact.
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from typing import Any

from standing_policy import Policy, StandingPolicy

SCHEMA_VERSION = "boundary-ledger/1"
MAX_ACTORS = 200
MAX_EDGES = 1000
SENSITIVITY = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}


class AnalysisError(ValueError):
    """The submitted workflow is malformed or outside the supported model."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _nonempty(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AnalysisError(f"{label} must be a non-empty string")
    return value.strip()


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AnalysisError(f"{label} must be a finite number")
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise AnalysisError(f"{label} must be a finite number")
    return number


def _validate(workflow: Any) -> dict[str, Any]:
    if not isinstance(workflow, dict):
        raise AnalysisError("workflow must be a JSON object")
    actors = workflow.get("actors")
    edges = workflow.get("invocations")
    domains = workflow.get("data_domains")
    evidence = workflow.get("evidence", [])
    if not isinstance(actors, list) or not actors or len(actors) > MAX_ACTORS:
        raise AnalysisError(f"actors must contain 1..{MAX_ACTORS} entries")
    if not isinstance(edges, list) or len(edges) > MAX_EDGES:
        raise AnalysisError(f"invocations must be a list of at most {MAX_EDGES} entries")
    if not isinstance(domains, dict):
        raise AnalysisError("data_domains must be an object mapping names to sensitivity labels")
    if not isinstance(evidence, list):
        raise AnalysisError("evidence must be a list")

    evidence_ids: set[str] = set()
    for i, item in enumerate(evidence):
        if not isinstance(item, dict):
            raise AnalysisError(f"evidence[{i}] must be an object")
        ref = _nonempty(item.get("id"), f"evidence[{i}].id")
        if ref in evidence_ids:
            raise AnalysisError(f"duplicate evidence id: {ref}")
        evidence_ids.add(ref)

    by_id: dict[str, dict[str, Any]] = {}
    for i, actor in enumerate(actors):
        if not isinstance(actor, dict):
            raise AnalysisError(f"actors[{i}] must be an object")
        actor_id = _nonempty(actor.get("id"), f"actors[{i}].id")
        if actor_id in by_id:
            raise AnalysisError(f"duplicate actor id: {actor_id}")
        if actor.get("type", "agent") not in ("agent", "tool"):
            raise AnalysisError(f"actors[{i}].type must be 'agent' or 'tool'")
        permissions = actor.get("permissions", [])
        reads, writes = actor.get("reads", []), actor.get("writes", [])
        if not isinstance(permissions, list) or not isinstance(reads, list) or not isinstance(writes, list):
            raise AnalysisError(f"actor {actor_id}: permissions, reads, and writes must be lists")
        normalized_permissions = []
        for j, permission in enumerate(permissions):
            if not isinstance(permission, dict):
                raise AnalysisError(f"actor {actor_id} permission[{j}] must be an object")
            normalized_permissions.append({
                "resource": _nonempty(permission.get("resource"), f"{actor_id} permission resource"),
                "operation": _nonempty(permission.get("operation"), f"{actor_id} permission operation"),
            })
        normalized_reads = [_nonempty(x, f"{actor_id}.reads item") for x in reads]
        normalized_writes = [_nonempty(x, f"{actor_id}.writes item") for x in writes]
        by_id[actor_id] = {**actor, "id": actor_id, "permissions": normalized_permissions,
                           "reads": normalized_reads, "writes": normalized_writes}

    for domain, level in domains.items():
        _nonempty(domain, "data domain name")
        if level not in SENSITIVITY:
            raise AnalysisError(f"data domain {domain!r} sensitivity must be one of {', '.join(SENSITIVITY)}")
    for actor in by_id.values():
        for domain in actor["reads"] + actor["writes"]:
            if domain not in domains:
                raise AnalysisError(f"actor {actor['id']} refers to undeclared data domain {domain!r}")

    adjacency: dict[str, list[tuple[str, list[str]]]] = {actor_id: [] for actor_id in by_id}
    for i, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise AnalysisError(f"invocations[{i}] must be an object")
        source = _nonempty(edge.get("from"), f"invocations[{i}].from")
        target = _nonempty(edge.get("to"), f"invocations[{i}].to")
        refs = edge.get("evidence", [])
        if source not in by_id or target not in by_id:
            raise AnalysisError(f"invocations[{i}] references an unknown actor")
        if not isinstance(refs, list) or any(not isinstance(ref, str) or ref not in evidence_ids for ref in refs):
            raise AnalysisError(f"invocations[{i}].evidence must contain known evidence ids")
        adjacency[source].append((target, sorted(set(refs))))

    for targets in adjacency.values():
        targets.sort(key=lambda item: item[0])

    policy = workflow.get("policy")
    if not isinstance(policy, dict):
        raise AnalysisError("policy must declare proxy, standing, baseline, and expected_effects")
    proxy = policy.get("proxy")
    standing = policy.get("standing")
    baseline = policy.get("baseline")
    effects = policy.get("expected_effects")
    if not isinstance(proxy, dict) or not isinstance(standing, list) or not standing:
        raise AnalysisError("policy.proxy must be an object and policy.standing a non-empty list")
    if not isinstance(baseline, dict) or not isinstance(effects, dict):
        raise AnalysisError("policy.baseline and policy.expected_effects must be objects")
    proxy_name = _nonempty(proxy.get("name"), "policy.proxy.name")
    standing_names = []
    for i, signal in enumerate(standing):
        if not isinstance(signal, dict):
            raise AnalysisError(f"policy.standing[{i}] must be an object")
        standing_names.append(_nonempty(signal.get("name"), f"policy.standing[{i}].name"))
    signal_names = [proxy_name] + standing_names
    if len(set(signal_names)) != len(signal_names):
        raise AnalysisError("policy signal names must be distinct")
    if set(baseline) != set(signal_names) or set(effects) != set(signal_names):
        raise AnalysisError("baseline and expected_effects must each provide exactly the proxy and every standing signal")
    for name in signal_names:
        _number(baseline[name], f"policy.baseline.{name}")
        _number(effects[name], f"policy.expected_effects.{name}")
    return {"actors": by_id, "adjacency": adjacency, "domains": domains,
            "evidence": evidence, "policy": policy, "proxy": proxy_name,
            "standing_names": standing_names, "signal_names": signal_names}


def _reachable(start: str, adjacency: dict[str, list[tuple[str, list[str]]]]) -> tuple[list[str], dict[str, list[str]]]:
    """Return deterministic transitive call reachability and one shortest path."""
    paths: dict[str, list[str]] = {start: [start]}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for target, _ in adjacency[current]:
            if target not in paths:
                paths[target] = paths[current] + [target]
                queue.append(target)
    return sorted(paths), paths


def _path_evidence(path: list[str], adjacency: dict[str, list[tuple[str, list[str]]]]) -> list[str]:
    refs: set[str] = set()
    for source, target in zip(path, path[1:]):
        refs.update(ref for next_target, edge_refs in adjacency[source] if next_target == target for ref in edge_refs)
    return sorted(refs)


def _closure_facts(actors: dict[str, dict[str, Any]], adjacency: dict[str, list[tuple[str, list[str]]]]) -> tuple[list[dict[str, Any]], dict[str, tuple[list[str], dict[str, list[str]]]]]:
    """Compute a finite ICG-style closure over calls and declared capabilities."""
    reach = {actor_id: _reachable(actor_id, adjacency) for actor_id in actors}
    facts: list[dict[str, Any]] = []
    for actor_id in sorted(actors):
        reachable, paths = reach[actor_id]
        for target in reachable:
            facts.append({"kind": "reachable", "from": actor_id, "to": target,
                          "path": paths[target], "evidence": _path_evidence(paths[target], adjacency)})
            if target == actor_id:
                continue
            for permission in sorted(actors[target]["permissions"], key=lambda p: (p["resource"], p["operation"])):
                facts.append({"kind": "potentially_reachable_permission", "from": actor_id,
                              "via": target, **permission, "path": paths[target],
                              "evidence": _path_evidence(paths[target], adjacency)})
    facts.sort(key=lambda f: (f["kind"], f.get("from", ""), f.get("to", ""), f.get("via", ""),
                              f.get("resource", ""), f.get("operation", "")))
    return facts, reach


def _findings(actors: dict[str, dict[str, Any]], domains: dict[str, str], adjacency: dict[str, list[tuple[str, list[str]]]], reach: dict[str, tuple[list[str], dict[str, list[str]]]]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for caller in sorted(actors):
        reachable, paths = reach[caller]
        own = {(p["resource"], p["operation"]) for p in actors[caller]["permissions"]}
        for target in reachable:
            if target == caller:
                continue
            for permission in actors[target]["permissions"]:
                key = (permission["resource"], permission["operation"])
                if key in own:
                    continue
                findings.append({
                    "id": f"CAP-{caller}-{target}-{permission['resource']}-{permission['operation']}",
                    "type": "delegated-capability-exposure", "severity": "review",
                    "summary": f"{caller} can invoke {target}, which declares {permission['operation']} on {permission['resource']}.",
                    "status": "potential exposure; not proof the capability was exercised",
                    "path": paths[target], "capability": {"resource": key[0], "operation": key[1]},
                    "evidence": _path_evidence(paths[target], adjacency),
                    "review_action": "Confirm invocation authorization and constrain the downstream tool scope.",
                })

        readers = [(actor_id, domain) for actor_id in reachable for domain in actors[actor_id]["reads"]
                   if SENSITIVITY[domains[domain]] >= SENSITIVITY["confidential"]]
        external_writers = [(actor_id, domain) for actor_id in reachable for domain in actors[actor_id]["writes"]
                            if domains[domain] == "external"]
        for reader, source_domain in readers:
            for writer, target_domain in external_writers:
                path = paths[writer]
                refs = set(_path_evidence(path, adjacency))
                if reader != caller:
                    refs.update(_path_evidence(paths[reader], adjacency))
                findings.append({
                    "id": f"FLOW-{caller}-{reader}-{writer}-{source_domain}-{target_domain}",
                    "type": "sensitive-to-external-path", "severity": "high",
                    "summary": f"Invocation closure from {caller} reaches a reader of {source_domain} and a writer to external domain {target_domain}.",
                    "status": "possible path only; data transfer and joint execution are not established",
                    "path": paths[reader] + (paths[writer][1:] if paths[writer] and paths[writer][0] == caller else paths[writer]),
                    "source_domain": source_domain, "target_domain": target_domain,
                    "evidence": sorted(refs),
                    "review_action": "Inspect actual argument/result paths, add data-loss controls, or remove the external write capability.",
                })
    findings.sort(key=lambda f: (f["type"], f["id"]))
    return findings


def _policy_decision(policy_data: dict[str, Any], proxy: str, standing_names: list[str], signal_names: list[str]) -> dict[str, Any]:
    raw_policy = {
        "name": _nonempty(policy_data.get("name", "workflow-impact-review"), "policy.name"),
        "proxy": {"name": proxy, "direction": "maximize"},
        "standing": policy_data["standing"],
        "window": 3,
        "min_observations": 2,
        "require_declared_effects": True,
    }
    try:
        policy = Policy.from_dict(raw_policy)
        evaluator = StandingPolicy(policy)
        baseline = {name: _number(policy_data["baseline"][name], f"baseline.{name}") for name in signal_names}
        evaluator.observe(baseline)
        evaluator.observe(baseline)
        decision = evaluator.judge({
            "action": "assess_workflow_change",
            "scale": 1.0,
            "expected": {name: _number(policy_data["expected_effects"][name], f"expected_effects.{name}")
                         for name in signal_names},
            "evidence": "workflow-declaration",
        })
    except (TypeError, ValueError) as error:
        raise AnalysisError(f"invalid Σᴿ policy declaration: {error}") from error
    return decision.to_dict()


def analyze(workflow: Any) -> dict[str, Any]:
    """Analyze a workflow and return a deterministic, self-verifying report."""
    model = _validate(workflow)
    actors, adjacency = model["actors"], model["adjacency"]
    closure, reach = _closure_facts(actors, adjacency)
    findings = _findings(actors, model["domains"], adjacency, reach)
    decision = _policy_decision(model["policy"], model["proxy"], model["standing_names"], model["signal_names"])
    source_hash = hashlib.sha256(_canonical(workflow)).hexdigest()
    report: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "workflow_id": _nonempty(workflow.get("id"), "workflow.id"),
        "title": _nonempty(workflow.get("title", workflow.get("id")), "workflow.title"),
        "input_sha256": source_hash,
        "analysis": {
            "actors": len(actors), "invocations": sum(len(v) for v in adjacency.values()),
            "closure_facts": len(closure), "findings": len(findings),
            "reachable_pairs": sum(1 for fact in closure if fact["kind"] == "reachable"),
        },
        "icg_closure": closure,
        "exposure_findings": findings,
        "sigma_r_policy_decision": decision,
        "evidence_register": sorted(model["evidence"], key=lambda e: e["id"]),
        "epistemic_limits": [
            "The invocation closure is a declared structural model; reachability means possible access, not observed execution.",
            "Sensitive-to-external findings are potential paths, not proof that data moved.",
            "Baseline readings and expected effects are participant-supplied declarations, not independently measured outcomes.",
            "A policy allow/block is a decision under the declared signals and assumptions, not a safety certification.",
            "This report does not constitute a Lean proof, external validation, or compliance attestation.",
        ],
    }
    report["report_sha256"] = hashlib.sha256(_canonical(report)).hexdigest()
    return report


def verify_report(report: Any) -> tuple[bool, str]:
    """Check the deterministic report digest; this does not authenticate its author."""
    if not isinstance(report, dict) or not isinstance(report.get("report_sha256"), str):
        return False, "report is missing report_sha256"
    claimed = report["report_sha256"]
    body = {key: value for key, value in report.items() if key != "report_sha256"}
    try:
        actual = hashlib.sha256(_canonical(body)).hexdigest()
    except (TypeError, ValueError):
        return False, "report is not canonical JSON data"
    if actual != claimed:
        return False, "report digest mismatch"
    return True, f"report digest verified: {actual} (integrity only; no author authentication)"
