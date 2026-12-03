# Boundary Ledger

**A local-first workflow analyzer and callable runtime gate for multi-agent systems.** Boundary Ledger computes possible downstream capability exposure from a declared call graph, evaluates explicit standing effects with the repository's existing Σᴿ policy, and provides a Python adapter that gates registered tool functions and records hash-chained receipts.

This targets a concrete deployment gap: permissions compose across agent/tool chains, while teams commonly inspect each component in isolation. The analyzer makes declared composition visible; the runtime gate can enforce a narrow contract when the host routes tool calls through it. Neither component discovers an undeclared tool nor protects calls that bypass the adapter.

## Run the application

Python 3.10+; no new third-party dependencies. From the repository root:

```bash
python -m BoundaryLedger.server
```

Open <http://127.0.0.1:8765>. The server binds to loopback by default. It provides workflow analysis and does not expose arbitrary executor registration or live tool execution over HTTP. Submitted workflow data is processed in memory; no external API calls are made.

## CLI and reproducibility

```bash
python -m BoundaryLedger.cli analyze BoundaryLedger/examples/support-workflow.json --output report.json
python -m BoundaryLedger.cli verify report.json
```

Canonical input and report SHA-256 digests make reports reproducible and modification-detectable. A digest is not a signature and does not authenticate author, source evidence, or runtime history. Keep input JSON and software revision with the report to replay it.

## Workflow declaration

See `examples/support-workflow.json`. It declares actors/tools and permissions, directed invocation edges, data domains (`public`, `internal`, `confidential`, `restricted`, `external`), evidence references, and a policy with proxy, standing signals, baseline readings, and expected effects. Evidence IDs are citations supplied by the workflow author; this tool does not verify them.

`policy.action_profiles` is required to initialize the runtime gate. Every profile binds an actor/resource/operation to explicitly declared expected signal effects and evidence references. Profiles cannot exceed permissions declared for the target actor. There is intentionally no implicit “safe” profile.

## Python runtime adapter

The host supplies an authenticated caller identity, fresh measured frames for every configured signal, a registered executor mapping, and a receipt path. The adapter rejects calls without a direct declared edge, matching target capability, profile, executor, or sufficient measurements. Σᴿ policy refusal is fail-closed; the executor is not called. Calls that pass are executed once and a receipt stores input/output digests, policy decision, and evidence references; raw payloads are not written.

```python
from BoundaryLedger.runtime import RuntimeGate
from BoundaryLedger.adapters import CallableToolAdapter

# Build workflow with policy.action_profiles, then configure the real tool function.
gate = RuntimeGate(workflow, {("crm-tool", "crm", "update"): update_crm}, "receipts.jsonl")
adapter = CallableToolAdapter(gate, caller_provider=authenticated_actor_id)
update = adapter.bind("crm-tool", "crm", "update")
result = update(payload={"case_id": "C-42"}, observations=trusted_recent_frames)
```

The host is a security boundary: do not accept `caller` from untrusted model text; do not use placeholder baselines; route every side-effecting call through the adapter. The library cannot authenticate the caller, attest measurements, or prevent bypasses. The JSON server does not host this runtime adapter.

## Frameworks and API

- **ICG (structural/geometric lens):** deterministic finite reachability closure over declared invocation edges, with shortest paths and evidence labels. This is a Python graph computation inspired by ICG concepts, not a runtime invocation of Lean or theorem proof.
- **Σᴿ (logical/relational lens):** explicit policy decisions use the existing `standing_policy` implementation unchanged. The analyzer's baseline is a declared input; the runtime adapter requires caller-supplied recent observation frames.
- **API:** `GET /api/health`; `POST /api/analyze`. The runtime gate is a Python library surface, not an HTTP endpoint.

Σᴿ and ICG remain distinct peer frameworks. The tool does not collapse one into the other.

## Receipts

The runtime JSONL receipt chain is tamper-evident for post-write edits and supports offline verification with `verify_chain(path)`. It is not digitally signed, does not authenticate an operator, and local file locking is process-local; concurrent multi-process writers to one receipt file are not supported. Use one writer or a transactional external log in deployment.

## Tests

```bash
python -m unittest discover -s Tests -p 'test_boundary_*.py' -v
```

## Limits

- Reachability means possible access under the declared graph; it does not prove execution or that authorization is bypassed.
- A sensitive-to-external finding does not prove data transfer or joint execution.
- Expected impact values and evidence references are assumptions/citations, not independently verified measurements.
- An `allow` is not safety certification. Python tests and Lean compilation do not establish that the model faithfully transcribes either framework, that the signals are valid, or that a deployment is secure or compliant.
- The current web app is an analyzer. The callable runtime gate is a Python integration surface and must be embedded and threat-modeled by the host.

## Development disposition

Candidate implementation; local terminal tests and CI have not been executed in this session. Triggers, shape, assumptions, residuals, rollback paths, and compatibility are summarized here to preserve reproducibility. No formal source files were changed.
