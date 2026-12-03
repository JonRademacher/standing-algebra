const EXAMPLE = {
  "id": "support-assistant-v1",
  "title": "Support assistant with CRM and web tools",
  "evidence": [
    {"id": "design-42", "description": "Reviewed workflow diagram", "uri": "internal://design/42"},
    {"id": "acl-17", "description": "Tool permission export", "uri": "internal://access/17"}
  ],
  "data_domains": {"customer_records": "confidential", "support_notes": "internal", "public_web": "external"},
  "actors": [
    {"id": "support-agent", "type": "agent", "reads": ["customer_records", "support_notes"], "writes": [], "permissions": [], "description": "Plans a support response"},
    {"id": "crm-tool", "type": "tool", "reads": [], "writes": [], "permissions": [{"resource": "crm", "operation": "update"}]},
    {"id": "research-agent", "type": "agent", "reads": [], "writes": ["public_web"], "permissions": [{"resource": "browser", "operation": "submit"}]}
  ],
  "invocations": [
    {"from": "support-agent", "to": "crm-tool", "evidence": ["acl-17"]},
    {"from": "support-agent", "to": "research-agent", "evidence": ["design-42"]}
  ],
  "policy": {
    "name": "support-workflow-review",
    "proxy": {"name": "resolution_rate", "direction": "maximize"},
    "standing": [
      {"name": "customer_privacy", "direction": "maximize", "floor": 0.4},
      {"name": "user_agency", "direction": "maximize", "floor": 0.5}
    ],
    "baseline": {"resolution_rate": 0.7, "customer_privacy": 0.9, "user_agency": 0.8},
    "expected_effects": {"resolution_rate": 0.08, "customer_privacy": -0.02, "user_agency": 0.0}
  }
};

const input = document.getElementById('workflow');
const error = document.getElementById('error');
const output = document.getElementById('output');
const empty = document.getElementById('empty');
const status = document.getElementById('status');
const btn = document.getElementById('analyze');

document.getElementById('loadExample').addEventListener('click', () => {
  input.value = JSON.stringify(EXAMPLE, null, 2);
  error.hidden = true;
});
document.getElementById('clear').addEventListener('click', () => {
  input.value = '';
  output.hidden = true;
  empty.hidden = false;
  status.textContent = 'Awaiting workflow';
  status.className = 'status';
  error.hidden = true;
});

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = String(text);
  return node;
}
function render(report) {
  output.replaceChildren();
  const metrics = el('div', 'metrics');
  for (const [value, label] of [
    [report.analysis.findings, 'potential findings'],
    [report.analysis.reachable_pairs, 'reachability facts'],
    [report.analysis.actors, 'actors']
  ]) {
    const card = el('div', 'metric'); card.append(el('strong', '', value), el('span', '', label)); metrics.append(card);
  }
  output.append(metrics);

  const verdict = report.sigma_r_policy_decision;
  const policy = el('section', `verdict ${verdict.admitted ? 'pass' : 'stop'}`);
  policy.append(el('div', 'verdict-label', `Σᴿ POLICY · ${verdict.status.toUpperCase()} · ${verdict.code}`));
  policy.append(el('p', '', (verdict.reasons || []).join(' ')));
  output.append(policy);

  const findingHeading = el('h3', 'subhead', 'Potential exposure paths');
  output.append(findingHeading);
  if (!report.exposure_findings.length) output.append(el('p', 'no-findings', 'No exposure path found under the declared model. This is not proof of absence outside the model.'));
  for (const finding of report.exposure_findings) {
    const card = el('article', `finding ${finding.severity === 'high' ? 'high' : ''}`);
    const head = el('div', 'finding-head'); head.append(el('span', 'tag', finding.type.replaceAll('-', ' ')), el('code', '', finding.id));
    card.append(head, el('p', '', finding.summary), el('p', 'path', (finding.path || []).join('  →  ')), el('p', 'hint', finding.status), el('p', 'review', `Review: ${finding.review_action}`));
    if (finding.evidence?.length) card.append(el('p', 'hint', `Evidence refs: ${finding.evidence.join(', ')}`));
    output.append(card);
  }
  const detail = document.createElement('details');
  const summary = el('summary', '', 'Reproducibility details and epistemic limits'); detail.append(summary);
  detail.append(el('p', 'hash', `Input SHA-256  ${report.input_sha256}`), el('p', 'hash', `Report SHA-256  ${report.report_sha256}`));
  const limits = document.createElement('ul');
  for (const item of report.epistemic_limits) limits.append(el('li', '', item));
  detail.append(limits);
  output.append(detail);

  const download = el('button', 'secondary', 'Download JSON report');
  download.addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(report, null, 2) + '\n'], {type: 'application/json'});
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${report.workflow_id}-boundary-report.json`; a.click(); URL.revokeObjectURL(a.href);
  });
  output.append(download);
  output.hidden = false;
  empty.hidden = true;
  status.textContent = 'Analysis complete'; status.className = 'status done';
}

btn.addEventListener('click', async () => {
  error.hidden = true;
  let workflow;
  try { workflow = JSON.parse(input.value); }
  catch (e) { error.textContent = `Invalid JSON: ${e.message}`; error.hidden = false; return; }
  btn.disabled = true; btn.textContent = 'Analyzing…'; status.textContent = 'Computing closure';
  try {
    const response = await fetch('/api/analyze', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(workflow)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    render(data);
  } catch (e) { error.textContent = e.message; error.hidden = false; status.textContent = 'Analysis failed'; }
  finally { btn.disabled = false; btn.innerHTML = 'Analyze exposure <span aria-hidden="true">→</span>'; }
});

document.getElementById('loadExample').click();
