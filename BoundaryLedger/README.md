# Boundary Ledger

**A local-first workflow impact analyzer for multi-agent AI systems.** Boundary Ledger computes which declared capabilities may be reachable through an invocation graph, flags modelled sensitive-to-external paths, applies the repository's existing Σᴿ policy implementation to declared impact deltas, and exports a deterministic JSON report.

This targets a concrete deployment gap: teams often review each agent and tool in isolation, while permissions and data pathways can compose across an orchestration graph. The product makes that composition visible and reviewable. It is not a universal fix for AI governance, and findings are possible paths under declared assumptions—not evidence of actual execution.

## Run the application

Python 3.10+; no new third-party dependencies. From the repository root:

```bash
python -m BoundaryLedger.server
```

Open <http://127.0.0.1:8765>. The server binds to loopback by default. To expose it on a network, explicitly choose a host and put appropriate access controls in front of it. Do not send sensitive workflow definitions to an untrusted host.

Load the built-in support-agent example, edit the JSON, and select **Analyze exposure**. The report can be downloaded as JSON. It is computed locally; this application makes no external API calls and does not persist submitted workflows.

## CLI and reproducibility

```bash
python -m BoundaryLedger.cli analyze BoundaryLedger/examples/support-workflow.json --output report.json
python -m BoundaryLedger.cli verify report.json
```

A report includes the canonical input SHA-256, sorted finite closure facts, potential exposure paths, the Σᴿ policy decision, declared evidence references, epistemic limits, and a report SHA-256. Equivalent JSON data yields the same report digest. The digest detects accidental or post-generation modification; it does **not** authenticate who created the report. Preserve the input JSON and software revision alongside the report for meaningful replay.

## Workflow input

The complete executable example is `examples/support-workflow.json`. Its top-level fields:

- `actors`: agents/tools, each with a unique `id`, optional `type`, `permissions` (`resource`, `operation`), and declared `reads`/`writes` data-domain names.
- `invocations`: directed `{from, to, evidence}` edges. Evidence values refer to IDs in the evidence register.
- `data_domains`: names classified as `public`, `internal`, `confidential`, `restricted`, or `external`.
- `evidence`: reference register (`id`, optional description/URI). References are labels supplied by the workflow author; the app does not fetch or authenticate them.
- `policy`: named `proxy`, non-empty `standing` signals (optional numeric floors), `baseline` readings, and `expected_effects`. Each mapping must cover exactly the proxy and all standing signals.

Baseline readings and expected effects are participant-supplied declarations. The current workflow analysis passes those effects to `standing_policy.StandingPolicy.judge`; it does not infer a real metric delta from the capability graph. A declared decrease in a standing signal is blocked under the existing policy rules. This preserves the distinction between structural access analysis and policy judgement.

## How the frameworks are used

- **ICG (structural/geometric lens):** the engine computes a finite directed invocation reachability closure. For each caller it records the shortest deterministic path to each reachable actor and derives potential downstream permissions. It separately finds cases where the closure reaches both a reader of confidential/restricted data and a writer to an external domain. These correspond to the repository's finite closure and interaction-boundary ideas; they are an executable finite graph model, not a call to Lean at runtime.
- **Σᴿ (logical/relational lens):** proposed effects are evaluated with the unchanged `standing_policy` code, given repeated baseline frames solely to satisfy its observation precondition. The policy's signals and decision are explicit. Σᴿ and ICG remain peer frameworks; neither is treated as a substitute for the other.
- **Audit:** the report uses canonical JSON hashes and keeps the evidence references and paths beside each finding. Hash verification establishes integrity of the exported bytes only, not source truth, provenance, execution history, or legal compliance.

## API

- `GET /api/health` — local service status.
- `POST /api/analyze` — JSON workflow object; returns the deterministic analysis report, or HTTP 400 with a validation message.

Request bodies are limited to 1 MB, workflows to 200 actors and 1,000 invocation edges. The HTTP server is a local demonstration surface, not a hardened multi-tenant deployment service.

## Reproduction checks

```bash
python -m unittest discover -s Tests -p 'test_boundary_ledger.py' -v
```

## Limits and intended use

- A call edge means an invocation is declared. Reachability is potential access, not proof an invocation happened or authorization is bypassed.
- A sensitive-to-external path means both capabilities are reachable in the declared call closure. It does not show that the same data is passed along the path or that the actions can execute together.
- Evidence IDs are unverified citations. Supply real, reviewable provenance outside this tool.
- Expected impact values are assumptions, not measured outcomes. The app does not attribute observed business impact causally.
- An `allow` is not a safety certification. A report is not a Lean proof, source-faithfulness result, external validation, or compliance attestation.
- This project does not execute agents, call external systems, revoke permissions, or roll back actions.

## Development and disposition

Trigger: identify an actionable gap between per-agent permission review and cross-agent/tool composition. Prior art in this repository includes standing-policy gates and the Standing Firewall; this application is complementary: it assesses a declared workflow graph and returns a replayable impact artifact rather than only screening one proposed action.

Minimal shape: workflow JSON → validation → ICG-inspired finite invocation closure → potential permission/data exposure paths → existing Σᴿ policy judgement on declared effects → stable report digest.

Dependencies: Python standard library and this repository's `standing_policy.py`; no external service. Counterexample/residual: real control flow, authorization semantics, data transfer, evidence quality, and metric effects may differ from declarations. Compatibility: standalone package under `BoundaryLedger/`; no changes to Σᴿ or ICG authoritative sources. Test plan: unit cases cover closure, exposure, policy refusal, deterministic hashing, tamper detection, and malformed input. Reopen this proposal if independently reviewed workflows demonstrate materially missed cases or create unacceptable false positives.

Rollback: remove `BoundaryLedger/` and `Tests/test_boundary_ledger.py`; no existing formal sources are changed. Current disposition: candidate implementation until local tests and CI are observed on the pushed branch.
