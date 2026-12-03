"""Small runtime invocation gate with hash-chained decision receipts.

This library only governs calls that an integrating host routes through it.
Caller identity, baseline measurements, action profiles, and the executor registry
must be supplied by a trusted host; they are not authenticated here.
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .engine import AnalysisError, _policy_decision, _validate

GENESIS = "0" * 64


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _event_hash(event: Mapping[str, Any]) -> str:
    body = {key: event.get(key) for key in ("seq", "at", "prev", "event")}
    return hashlib.sha256(_canonical(body)).hexdigest()


class ReceiptChain:
    """Append-only JSONL hash chain. Integrity is not authentication."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def append(self, event: Mapping[str, Any]) -> dict[str, Any]:
        with self._lock:
            entries = []
            if self.path.is_file():
                entries = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
            item = {"seq": len(entries), "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "prev": entries[-1]["hash"] if entries else GENESIS, "event": dict(event)}
            item["hash"] = _event_hash(item)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n")
            return item


def verify_chain(path: str | Path) -> tuple[bool, str]:
    """Recompute sequence, links and event hashes; no signer identity is checked."""
    log = Path(path)
    if not log.is_file():
        return False, f"no receipt chain at {log}"
    previous, count = GENESIS, 0
    try:
        lines = log.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, 1):
            if not line.strip():
                return False, f"line {number}: blank entry"
            item = json.loads(line)
            if item.get("seq") != count:
                return False, f"line {number}: sequence mismatch"
            if item.get("prev") != previous:
                return False, f"line {number}: previous hash mismatch"
            if item.get("hash") != _event_hash(item):
                return False, f"line {number}: hash mismatch"
            previous, count = item["hash"], count + 1
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as error:
        return False, f"receipt chain invalid: {error}"
    return True, f"{count} receipt(s) verified (integrity only; no author authentication)"


class InvocationDenied(PermissionError):
    """A runtime call was not admitted; the executor was not called."""

    def __init__(self, event: Mapping[str, Any]):
        self.event = dict(event)
        super().__init__(f"invocation denied: {event.get('reason', 'policy refusal')}")


class RuntimeGate:
    """Gate registered tool calls against declared topology, capability and Σᴿ policy.

    The integrating host must obtain `caller` from its own authenticated context,
    use a trusted measured baseline, register only real tool functions, and route
    every side-effecting call through `invoke`. This module cannot prevent bypasses
    around the host or establish truth of the measurements/evidence.
    """

    def __init__(self, workflow: Mapping[str, Any], executors: Mapping[tuple[str, str, str], Callable[..., Any]],
                 receipt_path: str | Path):
        model = _validate(dict(workflow))
        self.workflow = dict(workflow)
        self.model = model
        self.executors = dict(executors)
        self.receipts = ReceiptChain(receipt_path)
        self._call_lock = threading.RLock()
        policy = model["policy"]
        profiles = policy.get("action_profiles")
        if not isinstance(profiles, list) or not profiles:
            raise AnalysisError("runtime policy requires non-empty action_profiles; no implicit impact profile is safe")
        self.profiles: dict[tuple[str, str, str], dict[str, Any]] = {}
        ids = {item["id"] for item in model["evidence"]}
        signal_names = model["signal_names"]
        for index, profile in enumerate(profiles):
            if not isinstance(profile, dict):
                raise AnalysisError(f"policy.action_profiles[{index}] must be an object")
            actor = profile.get("actor")
            resource = profile.get("resource")
            operation = profile.get("operation")
            key = (actor, resource, operation)
            if any(not isinstance(part, str) or not part.strip() for part in key):
                raise AnalysisError(f"policy.action_profiles[{index}] requires actor/resource/operation")
            if actor not in model["actors"]:
                raise AnalysisError(f"action profile references unknown actor {actor!r}")
            if not any(p["resource"] == resource and p["operation"] == operation for p in model["actors"][actor]["permissions"]):
                raise AnalysisError(f"action profile exceeds declared capability for {actor!r}")
            if key in self.profiles:
                raise AnalysisError(f"duplicate action profile: {key}")
            effects = profile.get("expected_effects")
            refs = profile.get("evidence", [])
            if not isinstance(effects, dict) or set(effects) != set(signal_names):
                raise AnalysisError(f"action profile {key} must declare effects for exactly {signal_names}")
            if not isinstance(refs, list) or any(ref not in ids for ref in refs):
                raise AnalysisError(f"action profile {key} has unknown evidence references")
            self.profiles[key] = {"expected_effects": effects, "evidence": sorted(set(refs))}
        for key in self.executors:
            if key not in self.profiles:
                raise AnalysisError(f"registered executor {key!r} has no declared action profile")

    def invoke(self, *, caller: str, target: str, resource: str, operation: str,
               payload: Any, trace_id: str | None = None) -> Any:
        """Authorize, evaluate policy, execute once if admitted, and record a receipt.

        Raw payloads are never written to the log; only their canonical SHA-256 is.
        Executor results are also represented by a digest when serializable.
        """
        trace = trace_id or str(uuid.uuid4())
        key = (target, resource, operation)
        with self._call_lock:
            try:
                payload_hash = hashlib.sha256(_canonical(payload)).hexdigest()
            except (TypeError, ValueError) as error:
                raise AnalysisError(f"payload must be finite canonical JSON-compatible data: {error}") from error
            model = self.model
            adjacency = model["adjacency"]
            allowed = caller in model["actors"] and target in {t for t, _ in adjacency.get(caller, [])}
            actor = model["actors"].get(target)
            capability = bool(actor and any(p["resource"] == resource and p["operation"] == operation for p in actor["permissions"]))
            profile = self.profiles.get(key)
            executor = self.executors.get(key)
            reasons = []
            if not allowed:
                reasons.append("no declared direct invocation edge from trusted caller to target")
            if not capability:
                reasons.append("target does not declare this capability")
            if profile is None:
                reasons.append("no explicit action-impact profile")
            if executor is None:
                reasons.append("no executor registered for this capability")
            decision = None
            if not reasons:
                policy_data = dict(model["policy"])
                policy_data["expected_effects"] = profile["expected_effects"]
                decision = _policy_decision(policy_data, model["proxy"], model["standing_names"], model["signal_names"])
                if not decision["admitted"]:
                    reasons.append(f"Σᴿ policy refused: {decision['code']}")
            admitted = not reasons
            base_event = {
                "trace_id": trace, "caller": caller, "target": target,
                "resource": resource, "operation": operation,
                "payload_sha256": payload_hash, "admitted": admitted,
                "reason": "; ".join(reasons) if reasons else "admitted",
                "policy_decision": decision,
                "evidence": profile["evidence"] if profile else [],
                "policy_fingerprint": decision["fingerprint"] if decision else None,
            }
            if not admitted:
                self.receipts.append(base_event)
                raise InvocationDenied(base_event)
            try:
                result = executor(payload)
            except Exception as error:
                failed = {**base_event, "execution": "raised", "error_type": type(error).__name__}
                self.receipts.append(failed)
                raise
            try:
                result_hash = hashlib.sha256(_canonical(result)).hexdigest()
                result_status = "completed"
            except (TypeError, ValueError):
                result_hash = None
                result_status = "completed_result_not_json_hashable"
            self.receipts.append({**base_event, "execution": result_status, "result_sha256": result_hash})
            return result
