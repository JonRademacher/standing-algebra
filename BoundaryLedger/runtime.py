"""Small runtime invocation gate with hash-chained decision receipts.

The gate governs only calls routed through its host adapter. It does not
authenticate caller identity or attest measurements/evidence.
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .engine import AnalysisError, _policy_decision, _validate

GENESIS = "0" * 64


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _event_hash(event: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical({key: event.get(key) for key in ("seq", "at", "prev", "event")})).hexdigest()


class ReceiptChain:
    """Append-only hash chain. Integrity only; no signature or author identity."""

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
    """Recompute event sequence, links, and hashes; does not authenticate a signer."""
    log = Path(path)
    if not log.is_file():
        return False, f"no receipt chain at {log}"
    previous, count = GENESIS, 0
    try:
        for number, line in enumerate(log.read_text(encoding="utf-8").splitlines(), 1):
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
    """Call was refused before its executor ran."""

    def __init__(self, event: Mapping[str, Any]):
        self.event = dict(event)
        super().__init__(f"invocation denied: {event.get('reason', 'policy refusal')}")


class RuntimeGate:
    """Fail-closed gate for declared direct calls, capabilities, profiles and Σᴿ policy.

    A trusted host must supply authenticated caller identity and fresh measurements,
    and route all side effects through this gate. A manifest is not identity proof.
    """

    def __init__(self, workflow: Mapping[str, Any], executors: Mapping[tuple[str, str, str], Callable[..., Any]],
                 receipt_path: str | Path):
        self.workflow = dict(workflow)
        self.model = _validate(self.workflow)
        self.executors = dict(executors)
        self.receipts = ReceiptChain(receipt_path)
        self._call_lock = threading.RLock()
        policy = self.model["policy"]
        profiles = policy.get("action_profiles")
        if not isinstance(profiles, list) or not profiles:
            raise AnalysisError("runtime policy requires non-empty action_profiles; no implicit impact profile is safe")
        self.profiles: dict[tuple[str, str, str], dict[str, Any]] = {}
        evidence_ids = {item["id"] for item in self.model["evidence"]}
        signal_names = self.model["signal_names"]
        for index, profile in enumerate(profiles):
            if not isinstance(profile, dict):
                raise AnalysisError(f"policy.action_profiles[{index}] must be an object")
            actor, resource, operation = profile.get("actor"), profile.get("resource"), profile.get("operation")
            key = (actor, resource, operation)
            if any(not isinstance(part, str) or not part.strip() for part in key):
                raise AnalysisError(f"policy.action_profiles[{index}] requires actor/resource/operation")
            if actor not in self.model["actors"]:
                raise AnalysisError(f"action profile references unknown actor {actor!r}")
            if not any(p["resource"] == resource and p["operation"] == operation for p in self.model["actors"][actor]["permissions"]):
                raise AnalysisError(f"action profile exceeds declared capability for {actor!r}")
            if key in self.profiles:
                raise AnalysisError(f"duplicate action profile: {key}")
            effects, refs = profile.get("expected_effects"), profile.get("evidence", [])
            if not isinstance(effects, dict) or set(effects) != set(signal_names):
                raise AnalysisError(f"action profile {key} must declare effects for exactly {signal_names}")
            if not isinstance(refs, list) or any(not isinstance(ref, str) or ref not in evidence_ids for ref in refs):
                raise AnalysisError(f"action profile {key} has unknown evidence references")
            self.profiles[key] = {"expected_effects": effects, "evidence": sorted(set(refs))}
        if set(self.executors) != set(self.profiles):
            raise AnalysisError("registered executors and declared action profiles must have exactly the same keys")

    def invoke(self, *, caller: str, target: str, resource: str, operation: str, payload: Any,
               observations: Sequence[Mapping[str, Any]], trace_id: str | None = None) -> Any:
        """Screen and record a call; execute exactly once only when admitted.

        The host must provide at least two fresh, complete frames at call time.
        Payload/result contents are excluded from receipts; only canonical digests
        are stored. Use only finite JSON-compatible payloads.
        """
        trace = trace_id or str(uuid.uuid4())
        key = (target, resource, operation)
        with self._call_lock:
            try:
                payload_hash = hashlib.sha256(_canonical(payload)).hexdigest()
            except (TypeError, ValueError) as error:
                raise AnalysisError(f"payload must be finite canonical JSON-compatible data: {error}") from error
            model = self.model
            allowed = isinstance(caller, str) and caller in model["actors"] and target in {t for t, _ in model["adjacency"].get(caller, [])}
            actor = model["actors"].get(target)
            capability = bool(actor and any(p["resource"] == resource and p["operation"] == operation for p in actor["permissions"]))
            profile, executor = self.profiles.get(key), self.executors.get(key)
            reasons = []
            if not allowed: reasons.append("no declared direct invocation edge from trusted caller to target")
            if not capability: reasons.append("target does not declare this capability")
            if profile is None: reasons.append("no explicit action-impact profile")
            if executor is None: reasons.append("no executor registered for this capability")
            decision = None
            if not reasons:
                try:
                    decision = _policy_decision(model["policy"], model["proxy"], model["standing_names"],
                                                model["signal_names"], observations, profile["expected_effects"])
                except (AnalysisError, TypeError, ValueError) as error:
                    reasons.append(f"measurements/policy invalid: {error}")
                if decision is not None and not decision["admitted"]:
                    reasons.append(f"Σᴿ policy refused: {decision['code']}")
            event = {"trace_id": trace, "caller": caller, "target": target, "resource": resource,
                     "operation": operation, "payload_sha256": payload_hash, "admitted": not reasons,
                     "reason": "; ".join(reasons) if reasons else "admitted", "policy_decision": decision,
                     "evidence": profile["evidence"] if profile else [],
                     "policy_fingerprint": decision["fingerprint"] if decision else None}
            if reasons:
                self.receipts.append(event)
                raise InvocationDenied(event)
            try:
                result = executor(payload)
            except Exception as error:
                self.receipts.append({**event, "execution": "raised", "error_type": type(error).__name__})
                raise
            try:
                result_hash, execution = hashlib.sha256(_canonical(result)).hexdigest(), "completed"
            except (TypeError, ValueError):
                result_hash, execution = None, "completed_result_not_json_hashable"
            self.receipts.append({**event, "execution": execution, "result_sha256": result_hash})
            return result
