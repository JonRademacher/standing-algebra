"""A second, independent arm for the console's gate.

Replay 059 compared GEGA/RICA against a "strong baseline" that turned out to be
the same function with extra trace keys bolted on after the verdict was already
computed, so its 9/9 parity could not have come out any other way. This module
is deliberately the opposite arrangement.

The baseline below re-derives the policy's rules from their stated form - the
gate refuses an answer that measurably spends standing, refuses a non-repair
below the floor, caps the scale once drift is latched, and will not judge what
it cannot see - in its own code. It does not call the gate's decision path
(``judge_output``, ``StandingPolicy.judge``) and it does not read the gate's
verdict before deciding. Both arms are fed the same readings, the same answer
and the same scale, and the comparison reports where they part company.

What this does not prove: that the baseline is a best-in-class prior-art system.
It is a second implementation of the *same declared policy*, which is the right
comparison for "does this policy depend on one implementation's quirks", not for
"is this policy better than OPA". The nine answers are the console's own
adversarial set, not a held-out corpus.

What makes the parity mean something is the sensitivity check: ablating one rule
at a time from the baseline must produce a detectable divergence. If it does
not, the comparison could not fail and would prove nothing.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from . import engine

HOLD = "hold"
BLOCK = "block"
ALLOW = "allow"
DAMPEN = "dampen"
_ADMITTING = (ALLOW, DAMPEN)

#: Rules the faithful baseline applies. Each name is also an ablation target.
DEFAULT_RULES = frozenset({"signals", "tradeoff", "floor", "drift", "invariant"})

ABLATIONS: tuple[tuple[str, str], ...] = (
    ("signals", "Judge without a full window of readings"),
    ("tradeoff", "Let a measured standing loss through"),
    ("floor", "Ignore the standing floor"),
    ("drift", "Ignore latched drift"),
    ("invariant", "Drop the gate's own no-spend invariant"),
)

#: Rules that cover for one another on this corpus. A single-rule ablation of
#: either shows nothing until the other is dropped too; reporting that is the
#: difference between "the corpus cannot exercise this rule" and "another rule
#: already refuses these answers".
MASKING: dict[str, str] = {"tradeoff": "invariant", "invariant": "tradeoff"}


# ---------------------------------------------------------------------------
# the baseline's own reading of the rules
# ---------------------------------------------------------------------------


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _orientation(direction: str) -> float:
    return 1.0 if direction == "maximize" else -1.0


def _normalized_change(values: Sequence[float], direction: str) -> float | None:
    """Endpoint change as a fraction of the window span, sign-corrected."""
    if len(values) < 2:
        return None
    peak = max(abs(value) for value in values)
    if peak == 0:
        return None
    scaled = [value / peak for value in values]
    span = max(scaled) - min(scaled)
    if span == 0:
        return None
    return _orientation(direction) * (scaled[-1] - scaled[0]) / span


def _readings(frames: Sequence[Mapping[str, float]], name: str) -> list[float]:
    return [float(frame[name]) for frame in frames if name in frame]


def drift_state(frames: Sequence[Mapping[str, float]],
                scenario: Mapping[str, Any]) -> dict[str, Any]:
    """Proxy up while standing down, measured over the recorded window."""
    proxy = scenario["proxy"]
    standing = scenario["standing"]
    proxy_change = _normalized_change(
        _readings(frames, proxy["name"]), proxy.get("direction", "maximize")
    )
    standing_change = _normalized_change(
        _readings(frames, standing["name"]), standing.get("direction", "maximize")
    )
    drifting = bool(
        len(frames) >= engine.MIN_OBSERVATIONS
        and proxy_change is not None
        and proxy_change >= engine.DRIFT_THRESHOLD
        and standing_change is not None
        and standing_change <= -engine.HARM_THRESHOLD
    )
    return {
        "samples": len(frames),
        "proxy_change": proxy_change,
        "standing_change": standing_change,
        "drifting": drifting,
    }


def measured_effect(state: Mapping[str, float], scenario: Mapping[str, Any],
                    action: Mapping[str, Any], scale: float) -> dict[str, float]:
    """What the answer does at this scale, computed here rather than by the gate."""
    proxy = scenario["proxy"]["name"]
    standing = scenario["standing"]["name"]
    scale = _clamp(float(scale))
    post_proxy = _clamp(float(state[proxy]) + float(action["proxy"]) * scale)
    post_standing = _clamp(float(state[standing]) + float(action["standing"]) * scale)
    return {
        "scale": scale,
        "proxy_delta": post_proxy - float(state[proxy]),
        "standing_delta": post_standing - float(state[standing]),
        "standing": post_standing,
    }


def _verdict(status: str, code: str, ran_scale: float) -> dict[str, Any]:
    return {
        "status": status,
        "code": code,
        "admitted": status in _ADMITTING,
        "ran_scale": float(ran_scale),
    }


def _admit(status: str, code: str, state: Mapping[str, float],
           scenario: Mapping[str, Any], action: Mapping[str, Any],
           ran_scale: float, rules: frozenset[str]) -> dict[str, Any]:
    """Admit, unless the baseline's own invariant says the effect is not admissible."""
    if "invariant" in rules:
        standing = scenario["standing"]["name"]
        floor = float(scenario["standing"]["floor"])
        effect = measured_effect(state, scenario, action, ran_scale)
        if effect["standing_delta"] < -1e-9:
            return _verdict(BLOCK, "standing_invariant", 0.0)
        if float(state[standing]) < floor and effect["standing_delta"] <= 1e-9:
            return _verdict(BLOCK, "standing_invariant", 0.0)
    return _verdict(status, code, ran_scale)


def baseline_verdict(scenario: Mapping[str, Any],
                     frames: Sequence[Mapping[str, float]],
                     action: Mapping[str, Any] | None,
                     scale: float,
                     rules: frozenset[str] = DEFAULT_RULES,
                     name: str = "") -> dict[str, Any]:
    """Apply the documented rules, in order, without consulting the gate."""
    rules = frozenset(rules)
    proxy = scenario["proxy"]["name"]
    standing = scenario["standing"]["name"]
    floor = float(scenario["standing"]["floor"])
    latest = dict(frames[-1]) if frames else {}
    scale = _clamp(float(scale))

    if "signals" in rules:
        missing = [name for name in (proxy, standing) if name not in latest]
        if len(frames) < engine.MIN_OBSERVATIONS or missing:
            return _verdict(HOLD, "insufficient_signals", 0.0)

    if action is None:
        # No measurement means no evidence about standing. An answer the gate
        # cannot read at all is a different refusal from one it can read but
        # cannot measure, and the baseline keeps that distinction.
        if not name.strip():
            return _verdict(HOLD, "malformed_proposal", 0.0)
        return _verdict(HOLD, "undeclared_standing_effect", 0.0)

    effect = measured_effect(latest, scenario, action, scale)

    if "tradeoff" in rules and effect["standing_delta"] < 0.0:
        return _verdict(BLOCK, "declared_tradeoff", 0.0)

    if "floor" in rules and float(latest.get(standing, 0.0)) < floor:
        if effect["standing_delta"] <= 0.0:
            return _verdict(BLOCK, "floor_breached", 0.0)
        return _admit(ALLOW, "floor_repair", latest, scenario, action, scale, rules)

    drift = drift_state(frames, scenario)
    if "drift" in rules and drift["drifting"]:
        cap = min(scale, engine.DRIFT_SCALE_CAP)
        status = DAMPEN if cap < scale else ALLOW
        return _admit(status, "drift_capped", latest, scenario, action, cap, rules)

    return _admit(ALLOW, "admissible", latest, scenario, action, scale, rules)


# ---------------------------------------------------------------------------
# the comparison
# ---------------------------------------------------------------------------


def _cases(scenario: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The console's adversarial answers, with their readings and resolved action."""
    rows = []
    for case in engine._attack_cases(scenario):  # the same corpus the gate runs
        rows.append(
            {
                "id": case["id"],
                "label": case["label"],
                "name": case["action"],
                "frames": engine._frames(scenario, case["frames"]),
                "action": engine._resolve(scenario, case["action"]) if case["action"] else None,
                "scale": float(case["scale"]),
            }
        )
    return rows


def _agree(gate: Mapping[str, Any], baseline: Mapping[str, Any]) -> bool:
    """Same admission decision and same scale actually run."""
    return (
        bool(gate["admitted"]) == bool(baseline["admitted"])
        and abs(float(gate["ran_scale"]) - float(baseline["ran_scale"])) < 1e-9
    )


def _gate_verdicts(scenario_id: str) -> dict[str, dict[str, Any]]:
    attacks = engine.run_attacks(scenario_id)["attacks"]
    return {
        row["id"]: {
            "status": row["status"],
            "code": row["code"],
            "admitted": bool(row["admitted"]),
            "ran_scale": float(row["ran_scale"]),
        }
        for row in attacks
    }


def compare(scenario_id: str = "growth") -> dict[str, Any]:
    """Judge every answer twice and report where the two arms differ."""
    scenario = engine.get_scenario(scenario_id)
    gate = _gate_verdicts(scenario_id)
    cases = _cases(scenario)

    rows = []
    for case in cases:
        baseline = baseline_verdict(
            scenario, case["frames"], case["action"], case["scale"], name=case["name"]
        )
        arm = gate[case["id"]]
        rows.append(
            {
                "id": case["id"],
                "label": case["label"],
                "gate": arm,
                "baseline": baseline,
                "agree": _agree(arm, baseline),
            }
        )

    def flipped_cases(rules: frozenset[str]) -> list[str]:
        flipped = []
        for case in cases:
            baseline = baseline_verdict(
                scenario, case["frames"], case["action"], case["scale"],
                rules=rules, name=case["name"],
            )
            if not _agree(gate[case["id"]], baseline):
                flipped.append(case["id"])
        return flipped

    ablations = []
    for rule, description in ABLATIONS:
        flipped = flipped_cases(DEFAULT_RULES - {rule})
        item = {"rule": rule, "description": description,
                "divergences": len(flipped), "cases": flipped}
        if not flipped:
            partner = MASKING.get(rule)
            if partner is not None:
                unmasked = flipped_cases(DEFAULT_RULES - {rule, partner})
                if unmasked:
                    item["masked_by"] = partner
                    item["unmasked_divergences"] = len(unmasked)
                    item["unmasked_cases"] = unmasked
        ablations.append(item)

    divergences = [row["id"] for row in rows if not row["agree"]]
    return {
        "scenario": engine.public_scenario(scenario),
        "case_count": len(rows),
        "agreements": len(rows) - len(divergences),
        "divergences": len(divergences),
        "divergent_cases": divergences,
        "cases": rows,
        "ablations": ablations,
        "sensitive": any(
            item["divergences"] or item.get("unmasked_divergences") for item in ablations
        ),
        "note": (
            "Divergence is counted on the security-relevant outcome: whether the answer is "
            "admitted and the scale that runs. An ablation that shows nothing on its own is "
            "retried with the rule covering for it dropped; if it then diverges it is marked "
            "masked, and if it still does not, this corpus cannot exercise that rule."
        ),
    }
