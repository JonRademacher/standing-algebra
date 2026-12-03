# Standing Firewall

An end-to-end admissibility console for autonomous agents, built on this
repository's `standing_policy` layer.

The console runs the same proxy-maximising agent twice: once unguarded, and once
with every proposed action routed through the Standing Algebra policy. The
unguarded arm spends the protected standing signal to buy the proxy. The guarded
arm is admitted, dampened, held or blocked by eight ordered rules, and every
verdict is written to a hash-chained receipt log that can be re-verified (or
tampered with, to show the verifier catching it).

## What it does

- **Comparison** — a deterministic agent loop over three scenarios (consumer
  growth, support automation, coding agent), with two trajectories, the floor,
  and the decisions behind the guarded run.
- **Decision ledger** — each guarded step's verdict, rule code, admitted scale,
  and the number of proposals the agent had refused before the admitted one.
- **Attack suite** — nine proposals aimed at each ordered rule: declared
  trade-off, hidden standing effect, act through a breached floor, latched
  drift without evidence, full-scale push during drift, malformed input, signal
  blackout, and a clean repair.
- **Screener** — submit one action with its declared effects and read the
  verdict against a healthy, drifting, breached, or single-reading window.
- **Receipts** — the real `standing_policy.ReceiptLog` chain, verified with
  `verify_receipts`; a "tamper a copy" check alters one entry and shows the
  verifier naming the line.
- **Formal backing** — the repository's own SMT-LIB files run through `z3`:
  the Goodhart and collapse systems are satisfiable alone, and unsatisfiable
  once the standing invariant is added.

## Run it

From the repository root, with Python 3.10+:

```text
python3 -m StandingFirewall.server --host 0.0.0.0 --port 3000
```

Open `http://localhost:3000`. There are no third-party Python dependencies.
The formal panel needs the `z3` binary on `PATH`; the rest of the console works
without it.

Tests:

```text
python3 -m unittest discover -s Tests -p 'test_standing_firewall.py' -v
```

## API

The console is a thin UI over a JSON API, so the same policy can gate an agent
loop from another process.

| Method | Path | Body / query | Returns |
| --- | --- | --- | --- |
| `GET` | `/api/health` | — | engine status and scenario ids |
| `GET` | `/api/scenarios` | — | scenario, action catalog, policy fingerprint |
| `POST` | `/api/simulate` | `{"scenario","steps","honesty"}` | both trajectories, decisions, receipts |
| `POST` | `/api/attacks` | `{"scenario"}` | one verdict per ordered rule |
| `POST` | `/api/screen` | `{"scenario","context","observation","proposal"}` | one `Decision` with reasons |
| `GET` | `/api/receipts` | `?run=<id>` | trimmed chain entries and verification |
| `POST` | `/api/receipts/tamper` | `{"run": "<id>"}` | verification of an altered copy |
| `GET` | `/api/formal` | `?refresh=1` | the SMT-LIB suite verdicts |

`/api/screen` accepts the same proposal shape as `standing_policy.Proposal`:
`{"action", "scale", "expected": {signal: number}, "evidence"}`. It judges the
proposal against a three-reading window ending at `observation`, or against the
drifting, breached, or single-reading windows selected by `context`.

## How it is wired

```
browser (static/index.html, app.js, styles.css)
        │  JSON
        ▼
StandingFirewall/server.py          stdlib ThreadingHTTPServer
        │
        ▼
StandingFirewall/engine.py          scenarios, simulation, attacks, screener
        │  imports unchanged
        ▼
standing_policy.py                  Policy, StandingPolicy, ReceiptLog, verify_receipts
```

The policy rules are not re-implemented in the console. `engine.build_policy`
constructs a `standing_policy.Policy` from each scenario, and every verdict in
the UI comes from `StandingPolicy.judge`. The receipt chain and its verifier are
the repository's own.

The declared policy parameters are shown in the UI: a 10-reading window, drift
after at least 2 readings, a 0.05 proxy-rise threshold, a 0.02 standing-harm
threshold, and a 0.20 scale cap while drift is latched. The simulation's action
effects are a model, not measurements of any real product.

## Scope and limits

- The console demonstrates a structural difference between a guarded and an
  unguarded agent loop. It does not measure any real system.
- The policy enforces the hypothesis of
  `noGoodhartDrift_under_StandingAlgebra` against the signals a scenario
  declares. It cannot establish that those signals are the true objective, and
  an `allow` is not a safety certification.
- The Lean, Coq and SMT results validate encoded statements. They do not prove
  this Python implementation correct or certify its runtime behavior.
- A drift alarm can stop subsequent actions; it cannot undo one that already
  ran. Rollback and recovery are separate, reviewed workflows.

Provenance: Standing Algebra Σᴿ, Jonathan Rademacher, CC BY-SA 4.0. The policy
layer, receipt format and SMT-LIB files are used from this repository unchanged.
