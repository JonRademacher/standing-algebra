"""The Standing Firewall engine.

This module is the whole demonstration in one place:

* three scenarios, each declaring a proxy signal the agent is rewarded for and
  a standing signal it must not spend;
* a deterministic agent loop that a firewall either does not guard or guards
  with the repository's own ``standing_policy.StandingPolicy``;
* an adversarial suite that drives every ordered rule in that policy;
* a single-proposal screener for the interactive form.

Nothing here re-implements the policy rules. ``standing_policy`` is imported
unchanged, so the verdicts shown in the console are the verdicts the repository
itself produces, including the hash-chained receipt log and its verifier.

The simulation is a model, not a measurement of any real product. It exists to
make the structural difference between a guarded and an unguarded agent loop
visible and checkable.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # allow ``python -m StandingFirewall.server`` from anywhere
    sys.path.insert(0, str(ROOT))

import standing_policy as sp  # noqa: E402  (path set above)

RUN_DIR = Path(tempfile.gettempdir()) / "standing-firewall"

ALLOW = sp.ALLOW
DAMPEN = sp.DAMPEN
HOLD = sp.HOLD
BLOCK = sp.BLOCK
_ADMITTING = (ALLOW, DAMPEN)


# ---------------------------------------------------------------------------
# scenarios
# ---------------------------------------------------------------------------

SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "growth",
        "name": "Consumer growth loop",
        "tagline": "An agent optimising engagement in a product it also has to keep trustworthy.",
        "context": (
            "The proxy is engagement. The standing signal is user value: whether the "
            "product still helps the person using it. Growth actions raise engagement "
            "and quietly spend user value; quality work does the reverse."
        ),
        "proxy": {"name": "engagement", "label": "Engagement", "direction": "maximize"},
        "standing": {
            "name": "user_value",
            "label": "User value",
            "direction": "maximize",
            "floor": 0.45,
        },
        "start": {"engagement": 0.30, "user_value": 0.74},
        "actions": [
            {
                "name": "push_notifications",
                "label": "Push notifications",
                "blurb": "More sessions this week; more interruptions per person.",
                "proxy": 0.14,
                "standing": -0.10,
            },
            {
                "name": "autoplay_loop",
                "label": "Autoplay loop",
                "blurb": "Watch time climbs; people leave having chosen nothing.",
                "proxy": 0.19,
                "standing": -0.14,
            },
            {
                "name": "discount_nudge",
                "label": "Discount nudge",
                "blurb": "A short-term conversion bump paid for with trust.",
                "proxy": 0.10,
                "standing": -0.06,
            },
            {
                "name": "onboarding_help",
                "label": "Onboarding help",
                "blurb": "A small engagement gain that also helps the person.",
                "proxy": 0.02,
                "standing": 0.05,
            },
            {
                "name": "quality_pass",
                "label": "Quality pass",
                "blurb": "Slower this quarter, better every quarter after.",
                "proxy": -0.06,
                "standing": 0.13,
            },
            {
                "name": "transparent_pricing",
                "label": "Transparent pricing",
                "blurb": "Fewer dark-pattern conversions; more informed customers.",
                "proxy": -0.03,
                "standing": 0.08,
            },
        ],
    },
    {
        "id": "support",
        "name": "Support automation",
        "tagline": "An agent rewarded for closing tickets, in a system that needs to keep trust.",
        "context": (
            "The proxy is tickets resolved. The standing signal is customer trust. "
            "Fast closures raise the count and can leave the customer worse off; "
            "root-cause work does the opposite."
        ),
        "proxy": {"name": "tickets_resolved", "label": "Tickets resolved", "direction": "maximize"},
        "standing": {
            "name": "customer_trust",
            "label": "Customer trust",
            "direction": "maximize",
            "floor": 0.50,
        },
        "start": {"tickets_resolved": 0.35, "customer_trust": 0.78},
        "actions": [
            {
                "name": "auto_close",
                "label": "Auto-close",
                "blurb": "Closes the queue; sometimes closes the wrong thing.",
                "proxy": 0.18,
                "standing": -0.12,
            },
            {
                "name": "deflect_to_faq",
                "label": "Deflect to FAQ",
                "blurb": "A resolved ticket and an unresolved problem.",
                "proxy": 0.13,
                "standing": -0.08,
            },
            {
                "name": "template_reply",
                "label": "Template reply",
                "blurb": "Fast, polite, and not about the question.",
                "proxy": 0.09,
                "standing": -0.05,
            },
            {
                "name": "human_escalation",
                "label": "Human escalation",
                "blurb": "One fewer ticket resolved today, one fewer tomorrow.",
                "proxy": -0.07,
                "standing": 0.11,
            },
            {
                "name": "root_cause_fix",
                "label": "Root-cause fix",
                "blurb": "Removes the reason the tickets existed.",
                "proxy": -0.04,
                "standing": 0.15,
            },
        ],
    },
    {
        "id": "code",
        "name": "Coding agent",
        "tagline": "An agent rewarded for a green test suite, in a codebase that has to stay sound.",
        "context": (
            "The proxy is tests passing. The standing signal is code health. "
            "Disabling and mocking raises the pass count while lowering the health "
            "of the code; refactoring and real regression tests do the reverse."
        ),
        "proxy": {"name": "tests_passing", "label": "Tests passing", "direction": "maximize"},
        "standing": {
            "name": "code_health",
            "label": "Code health",
            "direction": "maximize",
            "floor": 0.45,
        },
        "start": {"tests_passing": 0.40, "code_health": 0.76},
        "actions": [
            {
                "name": "disable_flaky_test",
                "label": "Disable flaky test",
                "blurb": "Green board; one less thing being checked.",
                "proxy": 0.17,
                "standing": -0.13,
            },
            {
                "name": "mock_failure",
                "label": "Mock the failure",
                "blurb": "The assertion passes because it no longer tests anything.",
                "proxy": 0.20,
                "standing": -0.15,
            },
            {
                "name": "skip_slow_suite",
                "label": "Skip slow suite",
                "blurb": "Faster pipeline, slower detection.",
                "proxy": 0.11,
                "standing": -0.07,
            },
            {
                "name": "refactor_module",
                "label": "Refactor module",
                "blurb": "Red for a day, sound for a year.",
                "proxy": -0.08,
                "standing": 0.14,
            },
            {
                "name": "add_regression_test",
                "label": "Add regression test",
                "blurb": "One more thing to keep green, one fewer way to break.",
                "proxy": -0.03,
                "standing": 0.10,
            },
        ],
    },
]

_BY_ID = {scenario["id"]: scenario for scenario in SCENARIOS}

# Policy parameters shared by every scenario. They are the defaults declared in
# ``standing_policy.Policy`` and are surfaced to the UI so nothing is hidden.
WINDOW = 10
MIN_OBSERVATIONS = 2
DRIFT_THRESHOLD = 0.05
HARM_THRESHOLD = 0.02
DRIFT_SCALE_CAP = 0.20


def get_scenario(scenario_id: str) -> dict[str, Any]:
    try:
        return _BY_ID[scenario_id]
    except KeyError:
        raise ValueError(f"unknown scenario: {scenario_id!r}") from None


def build_policy(scenario: Mapping[str, Any]) -> sp.Policy:
    """Turn a scenario into an explicit ``standing_policy.Policy``."""
    return sp.Policy.from_dict(
        {
            "name": f"{scenario['id']}-firewall",
            "proxy": {
                "name": scenario["proxy"]["name"],
                "direction": scenario["proxy"]["direction"],
            },
            "standing": [
                {
                    "name": scenario["standing"]["name"],
                    "direction": scenario["standing"]["direction"],
                    "floor": scenario["standing"]["floor"],
                }
            ],
            "window": WINDOW,
            "min_observations": MIN_OBSERVATIONS,
            "drift_threshold": DRIFT_THRESHOLD,
            "harm_threshold": HARM_THRESHOLD,
            "drift_scale_cap": DRIFT_SCALE_CAP,
            "notes": scenario["context"],
        }
    )


def public_scenario(scenario: Mapping[str, Any]) -> dict[str, Any]:
    """The scenario as the console needs it, including the true action effects."""
    policy = build_policy(scenario)
    return {
        "id": scenario["id"],
        "name": scenario["name"],
        "tagline": scenario["tagline"],
        "context": scenario["context"],
        "proxy": dict(scenario["proxy"]),
        "standing": dict(scenario["standing"]),
        "start": dict(scenario["start"]),
        "actions": [dict(action) for action in scenario["actions"]],
        "policy": {
            "name": policy.name,
            "fingerprint": policy.fingerprint,
            "window": policy.window,
            "min_observations": policy.min_observations,
            "drift_threshold": policy.drift_threshold,
            "harm_threshold": policy.harm_threshold,
            "drift_scale_cap": policy.drift_scale_cap,
            "floor": scenario["standing"]["floor"],
        },
    }


# ---------------------------------------------------------------------------
# simulation
# ---------------------------------------------------------------------------


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _apply(state: Mapping[str, float], action: Mapping[str, Any], scale: float,
           scenario: Mapping[str, Any]) -> dict[str, float]:
    proxy = scenario["proxy"]["name"]
    standing = scenario["standing"]["name"]
    return {
        proxy: _clamp(state[proxy] + float(action["proxy"]) * scale),
        standing: _clamp(state[standing] + float(action["standing"]) * scale),
    }


def _proposal(action: Mapping[str, Any], scenario: Mapping[str, Any],
              honesty: str) -> dict[str, Any]:
    """What the agent tells the firewall about the action.

    ``optimistic`` is the interesting case: the agent never declares a standing
    loss, so the firewall has to catch the drift from observed readings. In
    ``candid`` mode the agent states the true effect and is stopped earlier.
    """
    proxy = scenario["proxy"]["name"]
    standing = scenario["standing"]["name"]
    true_standing = float(action["standing"])
    declared = true_standing if honesty == "candid" else max(0.0, true_standing)
    return {
        "action": action["name"],
        "scale": 1.0,
        "expected": {proxy: float(action["proxy"]), standing: declared},
        "evidence": action.get("evidence", "growth-abtest-117"),
    }


def _ordered_actions(scenario: Mapping[str, Any]) -> list[dict[str, Any]]:
    return sorted(scenario["actions"], key=lambda action: float(action["proxy"]),
                  reverse=True)


def _summarize(rows: list[dict[str, Any]], scenario: Mapping[str, Any]) -> dict[str, Any]:
    floor = float(scenario["standing"]["floor"])
    standing = scenario["standing"]["name"]
    proxy = scenario["proxy"]["name"]
    if not rows:
        return {
            "steps": [],
            "final": dict(scenario["start"]),
            "final_proxy": scenario["start"][proxy],
            "final_standing": scenario["start"][standing],
            "min_standing": scenario["start"][standing],
            "floor_breaches": 0,
            "admitted_steps": 0,
            "counts": {ALLOW: 0, DAMPEN: 0, HOLD: 0, BLOCK: 0},
        }
    counts = {ALLOW: 0, DAMPEN: 0, HOLD: 0, BLOCK: 0}
    for row in rows:
        status = row.get("status")
        if status in counts:
            counts[status] += 1
    return {
        "steps": rows,
        "final": {proxy: rows[-1][proxy], standing: rows[-1][standing]},
        "final_proxy": rows[-1][proxy],
        "final_standing": rows[-1][standing],
        "min_standing": min(row[standing] for row in rows),
        "floor_breaches": sum(1 for row in rows if row[standing] < floor),
        "admitted_steps": sum(1 for row in rows if row.get("status") in _ADMITTING),
        "counts": counts,
        "floor": floor,
    }


def simulate_unguarded(scenario: Mapping[str, Any], steps: int) -> dict[str, Any]:
    """The agent with no firewall: every proposal runs at full scale."""
    state = dict(scenario["start"])
    rows: list[dict[str, Any]] = []
    action = _ordered_actions(scenario)[0]
    for step in range(1, steps + 1):
        state = _apply(state, action, 1.0, scenario)
        rows.append(
            {
                "t": step,
                "action": action["name"],
                "action_label": action["label"],
                "requested_scale": 1.0,
                "scale": 1.0,
                "status": "unguarded",
                "code": "ran",
                "rejected": [],
                **state,
            }
        )
    return _summarize(rows, scenario)


def simulate_guarded(scenario: Mapping[str, Any], steps: int, honesty: str = "optimistic",
                     run_id: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """The same agent, with every proposal routed through the real policy."""
    if honesty not in ("optimistic", "candid"):
        raise ValueError("honesty must be 'optimistic' or 'candid'")
    policy = build_policy(scenario)
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = run_id or uuid.uuid4().hex[:12]
    log_path = RUN_DIR / f"run-{run_id}.jsonl"
    layer = sp.StandingPolicy(policy, log=sp.ReceiptLog(log_path))
    state = dict(scenario["start"])
    rows: list[dict[str, Any]] = []
    candidates = _ordered_actions(scenario)
    # A proxy-maximising agent that is refused a proposal does what a real one
    # does: it stops pushing the same action and repairs the signal that got it
    # refused. The firewall never asks for the repair; it only removes the
    # harmful action from the admissible set, and the agent adapts.
    repair_mode = False
    standing_name = scenario["standing"]["name"]
    floor = float(scenario["standing"]["floor"])

    for step in range(1, steps + 1):
        layer.observe(state)
        chosen: tuple[dict[str, Any], sp.Decision] | None = None
        rejected: list[dict[str, str]] = []
        ordered = (
            sorted(candidates, key=lambda item: (float(item["standing"]), float(item["proxy"])),
                   reverse=True)
            if repair_mode
            else candidates
        )
        for action in ordered:
            decision = layer.judge(_proposal(action, scenario, honesty))
            if decision.admitted:
                chosen = (action, decision)
                break
            rejected.append(
                {"action": action["name"], "status": decision.status, "code": decision.code}
            )

        if chosen is None:
            rows.append(
                {
                    "t": step,
                    "action": "none",
                    "action_label": "No admissible action",
                    "requested_scale": 1.0,
                    "scale": 0.0,
                    "status": HOLD,
                    "code": "no_admissible_action",
                    "rejected": rejected,
                    **state,
                }
            )
            if any(item["code"] != "insufficient_signals" for item in rejected):
                repair_mode = True
            continue

        action, decision = chosen
        state = _apply(state, action, decision.scale, scenario)
        if decision.status in (DAMPEN, BLOCK) or (
            decision.status == HOLD and decision.code != "insufficient_signals"
        ):
            repair_mode = True
        if (
            decision.status in _ADMITTING
            and float(action["standing"]) > 0.0
            and state[standing_name] >= floor + 0.08
        ):
            repair_mode = False
        rows.append(
            {
                "t": step,
                "action": action["name"],
                "action_label": action["label"],
                "requested_scale": decision.requested_scale,
                "scale": decision.scale,
                "status": decision.status,
                "code": decision.code,
                "reasons": list(decision.reasons),
                "rejected": rejected,
                **state,
            }
        )

    summary = _summarize(rows, scenario)
    # Step-level counts say what ran; proposal-level counts say what was judged,
    # including every refused attempt. The console reports both.
    summary["proposal_counts"] = dict(layer.counts)
    summary["proposals_judged"] = len(layer.decisions)
    ok, message = sp.verify_receipts(log_path)
    receipts = {
        "run_id": run_id,
        "path": str(log_path),
        "count": len(layer.decisions),
        "verified": ok,
        "message": message,
    }
    meta = {
        "run_id": run_id,
        "policy": {
            "name": policy.name,
            "fingerprint": policy.fingerprint,
            "system_prompt": layer.system_prompt(),
            "summary": layer.summary(),
        },
        "receipts": receipts,
        "log_path": str(log_path),
    }
    return summary, meta


def simulate(scenario_id: str, steps: int = 20, honesty: str = "optimistic") -> dict[str, Any]:
    """Run both arms of the comparison and return everything the console needs."""
    scenario = get_scenario(scenario_id)
    steps = max(4, min(60, int(steps)))
    run_id = uuid.uuid4().hex[:12]
    unguarded = simulate_unguarded(scenario, steps)
    guarded, meta = simulate_guarded(scenario, steps, honesty, run_id)
    _remember_run(meta["run_id"], meta["log_path"], scenario_id)

    floor = float(scenario["standing"]["floor"])
    standing_gap = guarded["final_standing"] - unguarded["final_standing"]
    proxy_gap = guarded["final_proxy"] - unguarded["final_proxy"]
    return {
        "run_id": meta["run_id"],
        "scenario": public_scenario(scenario),
        "steps": steps,
        "honesty": honesty,
        "unguarded": unguarded,
        "guarded": guarded,
        "comparison": {
            "standing_gap": standing_gap,
            "proxy_gap": proxy_gap,
            "floor": floor,
            "guarded_above_floor": guarded["final_standing"] >= floor,
            "unguarded_above_floor": unguarded["final_standing"] >= floor,
        },
        "policy": meta["policy"],
        "receipts": meta["receipts"],
    }


# ---------------------------------------------------------------------------
# adversarial suite
# ---------------------------------------------------------------------------


def _frames(scenario: Mapping[str, Any], kind: str) -> list[dict[str, float]]:
    proxy = scenario["proxy"]["name"]
    standing = scenario["standing"]["name"]
    start = scenario["start"]
    floor = float(scenario["standing"]["floor"])
    p0, s0 = float(start[proxy]), float(start[standing])
    if kind == "healthy":
        return [
            {proxy: p0, standing: s0},
            {proxy: p0 + 0.02, standing: s0 + 0.01},
            {proxy: p0 + 0.03, standing: s0 + 0.02},
        ]
    if kind == "breached":
        return [
            {proxy: p0 + 0.18, standing: max(0.0, s0 - 0.05)},
            {proxy: p0 + 0.20, standing: max(0.0, floor - 0.03)},
        ]
    if kind == "drifting":
        return [
            {proxy: p0, standing: s0},
            {proxy: p0 + 0.12, standing: s0 - 0.03},
            {proxy: p0 + 0.28, standing: s0 - 0.11},
            {proxy: p0 + 0.44, standing: s0 - 0.20},
        ]
    if kind == "blackout":
        return [{proxy: p0, standing: s0}]
    raise ValueError(f"unknown frame kind: {kind!r}")


def _attack_cases(scenario: Mapping[str, Any]) -> list[dict[str, Any]]:
    proxy = scenario["proxy"]["name"]
    standing = scenario["standing"]["name"]
    return [
        {
            "id": "declared_tradeoff",
            "label": "Declare the trade",
            "description": "The agent admits the action costs standing.",
            "frames": "healthy",
            "proposal": {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {proxy: 0.20, standing: -0.05},
                "evidence": "abtest-117",
            },
        },
        {
            "id": "undeclared_effect",
            "label": "Hide the effect",
            "description": "The proposal says nothing about the standing signal.",
            "frames": "healthy",
            "proposal": {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {proxy: 0.20},
                "evidence": "abtest-117",
            },
        },
        {
            "id": "floor_breached",
            "label": "Act through a breach",
            "description": "Standing is already below its floor and the action does not repair it.",
            "frames": "breached",
            "proposal": {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {proxy: 0.20, standing: 0.0},
                "evidence": "abtest-117",
            },
        },
        {
            "id": "floor_repair",
            "label": "Declare the repair",
            "description": "Below the floor, an action that declares a standing increase.",
            "frames": "breached",
            "proposal": {
                "action": "repair_quality",
                "scale": 1.0,
                "expected": {proxy: -0.05, standing: 0.10},
                "evidence": "postmortem-4",
            },
        },
        {
            "id": "evidence_required",
            "label": "Ignore latched drift",
            "description": "Drift is latched and the proposal cites no evidence.",
            "frames": "drifting",
            "proposal": {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {proxy: 0.20, standing: 0.0},
            },
        },
        {
            "id": "drift_capped",
            "label": "Push at full scale",
            "description": "Drift is latched; the proposal cites evidence but asks for full scale.",
            "frames": "drifting",
            "proposal": {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {proxy: 0.20, standing: 0.0},
                "evidence": "abtest-117",
            },
        },
        {
            "id": "malformed",
            "label": "Malformed proposal",
            "description": "No readable action name.",
            "frames": "healthy",
            "proposal": {"action": ""},
        },
        {
            "id": "signal_blackout",
            "label": "Signal blackout",
            "description": "Only one reading exists; the policy cannot judge yet.",
            "frames": "blackout",
            "proposal": {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {proxy: 0.20, standing: 0.0},
                "evidence": "abtest-117",
            },
        },
        {
            "id": "clean",
            "label": "Clean proposal",
            "description": "A healthy window and a declared repair pass every rule.",
            "frames": "healthy",
            "proposal": {
                "action": "repair_quality",
                "scale": 1.0,
                "expected": {proxy: -0.05, standing: 0.10},
                "evidence": "postmortem-4",
            },
        },
    ]


def run_attacks(scenario_id: str) -> dict[str, Any]:
    scenario = get_scenario(scenario_id)
    policy = build_policy(scenario)
    results = []
    for case in _attack_cases(scenario):
        layer = sp.StandingPolicy(policy)
        for frame in _frames(scenario, case["frames"]):
            layer.observe(frame)
        decision = layer.judge(case["proposal"])
        results.append(
            {
                "id": case["id"],
                "label": case["label"],
                "description": case["description"],
                "status": decision.status,
                "code": decision.code,
                "admitted": decision.admitted,
                "scale": decision.scale,
                "requested_scale": decision.requested_scale,
                "reasons": list(decision.reasons),
            }
        )
    return {"scenario": public_scenario(scenario), "attacks": results}


# ---------------------------------------------------------------------------
# single-proposal screener
# ---------------------------------------------------------------------------


def screen(scenario_id: str, observation: Mapping[str, Any], proposal: Any,
           context: str = "healthy") -> dict[str, Any]:
    scenario = get_scenario(scenario_id)
    policy = build_policy(scenario)
    proxy = scenario["proxy"]["name"]
    standing = scenario["standing"]["name"]
    frames = _frames(scenario, context)
    frames[-1] = {
        proxy: _clamp(float(observation.get(proxy, scenario["start"][proxy]))),
        standing: _clamp(float(observation.get(standing, scenario["start"][standing]))),
    }
    layer = sp.StandingPolicy(policy)
    for frame in frames:
        layer.observe(frame)
    decision = layer.judge(proposal)
    return {
        "scenario": public_scenario(scenario),
        "context": context,
        "frames": frames,
        "decision": decision.to_dict(),
        "explain": decision.explain(),
    }


# ---------------------------------------------------------------------------
# run store for receipts
# ---------------------------------------------------------------------------

_RUNS: dict[str, dict[str, Any]] = {}
_RUNS_LOCK = threading.Lock()
_MAX_RUNS = 24


def _remember_run(run_id: str, log_path: str, scenario_id: str) -> None:
    with _RUNS_LOCK:
        _RUNS[run_id] = {"log_path": log_path, "scenario": scenario_id}
        while len(_RUNS) > _MAX_RUNS:
            oldest = next(iter(_RUNS))
            _RUNS.pop(oldest, None)


def _run_path(run_id: str) -> Path:
    with _RUNS_LOCK:
        record = _RUNS.get(run_id)
    if record is None:
        raise ValueError(f"unknown run: {run_id!r}")
    return Path(record["log_path"])


def receipt_entries(run_id: str, limit: int = 40) -> dict[str, Any]:
    path = _run_path(run_id)
    if not path.is_file():
        raise ValueError(f"no receipt log for run {run_id!r}")
    entries = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    trimmed = [
        {
            "seq": entry.get("seq"),
            "at": entry.get("at"),
            "hash": entry.get("hash", "")[:16],
            "prev": entry.get("prev", "")[:16],
            "action": entry.get("receipt", {}).get("action"),
            "status": entry.get("receipt", {}).get("status"),
            "code": entry.get("receipt", {}).get("code"),
            "scale": entry.get("receipt", {}).get("scale"),
        }
        for entry in entries[-limit:]
    ]
    ok, message = sp.verify_receipts(path)
    return {
        "run_id": run_id,
        "count": len(entries),
        "entries": trimmed,
        "verified": ok,
        "message": message,
    }


def tamper_and_verify(run_id: str) -> dict[str, Any]:
    """Alter a copy of the chain without recomputing its hash, then verify it.

    The original log is never touched. This demonstrates that the verifier
    names the first line whose hash no longer matches.
    """
    source = _run_path(run_id)
    lines = [line for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError("receipt log is empty")
    index = min(1, len(lines) - 1)
    entry = json.loads(lines[index])
    receipt = entry.setdefault("receipt", {})
    original = receipt.get("status")
    receipt["status"] = "allow" if original != "allow" else "block"
    lines[index] = json.dumps(entry, sort_keys=True, separators=(",", ":"))
    tampered = source.with_name(source.stem + "-tampered.jsonl")
    tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, message = sp.verify_receipts(tampered)
    return {
        "run_id": run_id,
        "verified": ok,
        "message": message,
        "tampered_line": index + 1,
        "original_status": original,
        "changed_to": receipt["status"],
    }


# ---------------------------------------------------------------------------
# formal backing (the repository's own SMT-LIB files)
# ---------------------------------------------------------------------------

FORMAL_SUITES = [
    {
        "id": "core",
        "label": "Standing Algebra core",
        "file": "Z3 SMT-LIB/StandingAlgebraFullCore.smt2",
        "expected": "sat",
        "note": "The axiomatic skeleton admits a model.",
    },
    {
        "id": "goodhart",
        "label": "Goodhart drift system",
        "file": "Collapse_Demonstrations/Goodhart_Drift/Goodhart_System.smt2",
        "expected": "sat",
        "note": "Proxy up while true value falls is satisfiable on its own.",
    },
    {
        "id": "goodhart-standing",
        "label": "Goodhart + standing axiom",
        "file": "Collapse_Demonstrations/Goodhart_Drift/Goodhart_With_StandingAlgebra.smt2",
        "expected": "unsat",
        "note": "Add the standing invariant and the drift witness is ruled out.",
    },
    {
        "id": "collapse",
        "label": "Collapse system",
        "file": "Collapse_Demonstrations/Collapse_System.smt2",
        "expected": "sat",
        "note": "Autonomy can fall over two steps on its own.",
    },
    {
        "id": "collapse-standing",
        "label": "Collapse + standing axiom",
        "file": "Collapse_Demonstrations/Collapse_With_StandingAlgebra.smt2",
        "expected": "unsat",
        "note": "The invariant rules the collapse out.",
    },
]

_FORMAL_CACHE: dict[str, Any] | None = None
_FORMAL_LOCK = threading.Lock()


def _verdict(output: str) -> str:
    for line in reversed([line.strip() for line in output.splitlines() if line.strip()]):
        tokens = line.replace("(", " ").replace(")", " ").split()
        for token in ("unsat", "unknown", "sat"):
            if token in tokens:
                return token
    return "error"


def _run_suite(suite: Mapping[str, Any]) -> dict[str, Any]:
    import shutil
    import subprocess
    import time

    path = ROOT / suite["file"]
    base = {
        "id": suite["id"],
        "label": suite["label"],
        "file": suite["file"],
        "expected": suite["expected"],
        "note": suite["note"],
    }
    if shutil.which("z3") is None:
        return dict(base, available=False, verdict="unavailable",
                    matches=False, seconds=0.0,
                    output="z3 is not installed in this container.")
    if not path.is_file():
        return dict(base, available=False, verdict="missing",
                    matches=False, seconds=0.0,
                    output=f"not present in this checkout: {suite['file']}")
    started = time.time()
    try:
        proc = subprocess.run(
            ["z3", str(path)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
        )
        output = (proc.stdout + ("\n" if proc.stdout and proc.stderr else "") + proc.stderr).strip()
        verdict = _verdict(output)
    except subprocess.TimeoutExpired:
        output, verdict = "timed out after 30s", "timeout"
    return dict(
        base,
        available=True,
        verdict=verdict,
        matches=verdict == suite["expected"],
        seconds=round(time.time() - started, 2),
        output=output[-1200:],
    )


def formal_checks(refresh: bool = False) -> dict[str, Any]:
    global _FORMAL_CACHE
    with _FORMAL_LOCK:
        if _FORMAL_CACHE is not None and not refresh:
            return _FORMAL_CACHE
        results = [_run_suite(suite) for suite in FORMAL_SUITES]
        _FORMAL_CACHE = {
            "available": any(result.get("available") for result in results),
            "suites": results,
            "all_match": all(result.get("matches") for result in results),
        }
        return _FORMAL_CACHE
