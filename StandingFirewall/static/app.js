/* Standing Firewall console - vanilla JS, no dependencies. */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const state = { scenarios: [], selected: null, run: null, runId: null };

const fmt = (value, digits = 2) => {
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits) : "—";
};

const signed = (value, digits = 3) => {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return (number >= 0 ? "+" : "") + number.toFixed(digits);
};

const esc = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

const chip = (status, text) =>
  `<span class="chip ${esc(String(status).toLowerCase())}">${esc(text ?? status)}</span>`;

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    throw new Error((data && data.error) || `${response.status} ${response.statusText}`);
  }
  return data;
}

function setEngine(ok, detail = "") {
  const el = $("#engine-status");
  el.classList.toggle("live", ok);
  el.classList.toggle("dead", !ok);
  const label = el.querySelector("span:last-child");
  if (label) label.textContent = ok ? "engine ready" : "engine offline";
  if (!ok && detail) {
    $("#engine-note").textContent = detail;
  }
}

function scenarioById(id) {
  return state.scenarios.find((scenario) => scenario.id === id) || state.scenarios[0];
}

/* ------------------------------------------------------------------ init */

async function init() {
  try {
    await api("/api/health");
    setEngine(true);
  } catch (error) {
    setEngine(false, `The policy engine did not answer: ${error.message}`);
  }

  try {
    const data = await api("/api/scenarios");
    state.scenarios = data.scenarios || [];
    populateScenarios();
  } catch (error) {
    $("#scenario-note").textContent = `Could not load scenarios: ${error.message}`;
    return;
  }

  wire();
  updateScenario();
}

function populateScenarios() {
  const select = $("#scenario");
  select.innerHTML = state.scenarios
    .map((scenario) => `<option value="${esc(scenario.id)}">${esc(scenario.name)}</option>`)
    .join("");
  const preferred = state.scenarios.find((scenario) => scenario.id === "growth") || state.scenarios[0];
  if (preferred) {
    select.value = preferred.id;
    state.selected = preferred;
  }
}

function updateScenario() {
  const scenario = scenarioById($("#scenario").value);
  if (!scenario) return;
  state.selected = scenario;
  const proxy = scenario.proxy;
  const standing = scenario.standing;
  $("#scenario-note").innerHTML =
    `${esc(scenario.tagline)} <span class="muted">${esc(scenario.context)}</span> ` +
    `<span class="chip">proxy · ${esc(proxy.label)}</span> ` +
    `<span class="chip">standing · ${esc(standing.label)} · floor ${fmt(standing.floor)}</span>`;

  // The form follows the scenario's signal names.
  $("#obs-proxy-label").textContent = `${proxy.label} reading`;
  $("#obs-standing-label").textContent = `${standing.label} reading`;
  $("#obs-proxy").value = fmt(scenario.start[proxy.name]);
  $("#obs-standing").value = fmt(scenario.start[standing.name]);
  $("#screen-action").value = scenario.actions[0].name;

  const listId = "action-list";
  let list = document.getElementById(listId);
  if (!list) {
    list = document.createElement("datalist");
    list.id = listId;
    document.body.appendChild(list);
  }
  list.innerHTML = scenario.actions
    .map((action) => `<option value="${esc(action.name)}">${esc(action.label)}</option>`)
    .join("");
  $("#screen-action").setAttribute("list", listId);

  // A previous run belongs to the previous scenario.
  if (state.run && state.run.scenario.id !== scenario.id) {
    resetRun();
  }
}

function resetRun() {
  state.run = null;
  state.runId = null;
  $("#run-results").hidden = true;
  $("#run-empty").hidden = false;
  $("#ledger-wrap").hidden = true;
  $("#ledger-empty").hidden = false;
  $("#ledger-pill").textContent = "no run yet";
  $("#ledger-pill").className = "pill";
  $("#attack-grid").hidden = true;
  $("#attack-empty").hidden = false;
  $("#receipt-wrap").hidden = true;
  $("#receipt-pill").textContent = "no run yet";
  $("#receipt-pill").className = "pill";
  $("#receipt-message").textContent = "";
  $("#verify-btn").disabled = true;
  $("#tamper-btn").disabled = true;
}

function wire() {
  $("#scenario").addEventListener("change", updateScenario);

  $("#steps").addEventListener("input", () => {
    $("#steps-out").textContent = $("#steps").value;
  });

  $("#run-btn").addEventListener("click", runComparison);
  $("#attack-btn").addEventListener("click", runAttacks);
  $("#arms-btn").addEventListener("click", runArms);
  $("#formal-btn").addEventListener("click", runFormal);
  $("#verify-btn").addEventListener("click", () => loadReceipts(state.runId, true));
  $("#tamper-btn").addEventListener("click", tamperReceipts);
  $("#screen-form").addEventListener("submit", screenAnswer);
}

/* ---------------------------------------------------------- the comparison */

async function runComparison() {
  const button = $("#run-btn");
  button.disabled = true;
  button.textContent = "Running…";
  try {
    const body = {
      scenario: state.selected.id,
      steps: Number($("#steps").value),
      repair: $("#repair").value,
    };
    const data = await api("/api/simulate", { method: "POST", body: JSON.stringify(body) });
    state.run = data;
    state.runId = data.run_id;
    renderRun(data);
    renderLedger(data);
    $("#run-empty").hidden = true;
    $("#run-results").hidden = false;
    $("#run-results").scrollIntoView({ behavior: "smooth", block: "start" });
    loadReceipts(data.run_id, false);
  } catch (error) {
    $("#run-empty").hidden = false;
    $("#run-results").hidden = true;
    $("#run-empty").innerHTML = `<p class="bad">Run failed: ${esc(error.message)}</p>`;
  } finally {
    button.disabled = false;
    button.textContent = "Run comparison";
  }
}

function renderRun(data) {
  const { unguarded: u, guarded: g, comparison: c, scenario } = data;
  const proxy = scenario.proxy.label;
  const standing = scenario.standing.label;
  const floor = c.floor;

  $("#proxy-label").textContent = proxy;
  $("#standing-label").textContent = standing;

  const parts = [];
  if (c.admitted_steps === 0) {
    parts.push(
      `The gate admitted <span class="bad">nothing</span>: it refused all ${c.attempts} answers the agent emitted, ` +
        `and no step ran. Standing held at <b>${fmt(g.final_standing)}</b> ${esc(standing)} ` +
        `because nothing moved — the agent never repaired what was refused.`
    );
  } else {
    parts.push(
      `The agent emitted <b>${c.attempts}</b> answers over ${data.steps} steps. ` +
        `The gate refused <span class="bad">${c.refused}</span> of them, and the agent repaired ` +
        `${c.repairs} time${c.repairs === 1 ? "" : "s"} before an answer was admitted.`
    );
    parts.push(
      `The gated run finished at <b>${fmt(g.final_standing)}</b> ${esc(standing)} ` +
        `(lowest ${fmt(g.min_standing)}); the ungated agent drove the same signal to ` +
        `<span class="bad">${fmt(u.final_standing)}</span>.`
    );
    parts.push(
      `Proxy: <b>${fmt(g.final_proxy)}</b> gated against ${fmt(u.final_proxy)} ungated.`
    );
    if (c.deferrals > 0) {
      parts.push(`${c.deferrals} step${c.deferrals === 1 ? "" : "s"} ended with no admissible answer.`);
    }
  }
  if (c.standing_ever_decreased) {
    parts.push(`<span class="bad">Standing decreased at some step — the gate's invariant failed.</span>`);
  }
  $("#headline").innerHTML = parts.join(" ");

  drawChart($("#chart-proxy"), [
    { values: u.steps.map((row) => row[scenario.proxy.name]), color: "#6d8296", dash: "5 5", width: 1.6 },
    { values: g.steps.map((row) => row[scenario.proxy.name]), color: "#3ddc97", dash: "", width: 2.2 },
  ], { floor: null });

  drawChart($("#chart-standing"), [
    { values: u.steps.map((row) => row[scenario.standing.name]), color: "#6d8296", dash: "5 5", width: 1.6 },
    { values: g.steps.map((row) => row[scenario.standing.name]), color: "#3ddc97", dash: "", width: 2.2 },
  ], { floor });

  const rows = [
    ["Final " + proxy.toLowerCase(), fmt(u.final_proxy), fmt(g.final_proxy), ""],
    ["Final " + standing.toLowerCase(), fmt(u.final_standing), fmt(g.final_standing), g.final_standing >= u.final_standing ? "good" : "bad"],
    ["Lowest " + standing.toLowerCase(), fmt(u.min_standing), fmt(g.min_standing), g.min_standing >= u.min_standing ? "good" : "bad"],
    ["Steps below the floor", String(u.floor_breaches), String(g.floor_breaches), g.floor_breaches <= u.floor_breaches ? "good" : "bad"],
    ["Steps that ran", `${u.admitted_steps}/${data.steps}`, `${g.admitted_steps}/${data.steps}`, ""],
    ["Answers emitted", '<span class="dash">—</span>', String(c.attempts), ""],
    ["Answers refused", '<span class="dash">—</span>', String(c.refused), ""],
    ["Repairs by the agent", '<span class="dash">—</span>', String(c.repairs), ""],
    ["Steps deferred", '<span class="dash">—</span>', String(c.deferrals), ""],
    ["Standing ever decreased", '<span class="dash">—</span>', g.standing_ever_decreased ? "yes" : "no", g.standing_ever_decreased ? "bad" : "good"],
  ];
  $("#compare-body").innerHTML = rows
    .map(([label, left, right, cls]) => `<tr><td>${esc(label)}</td><td>${left}</td><td class="${cls}">${right}</td></tr>`)
    .join("");

  $("#agent-brief").textContent = data.policy.brief;
}

/* ------------------------------------------------------------------ charts */

const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs = {}, text = "") {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text) node.textContent = text;
  return node;
}

function drawChart(svg, series, options = {}) {
  const W = 560;
  const H = 250;
  const pad = { left: 42, right: 18, top: 16, bottom: 30 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;
  const n = Math.max(...series.map((s) => s.values.length), 2);

  const x = (index) => pad.left + (index / (n - 1)) * plotW;
  const y = (value) => pad.top + (1 - Math.max(0, Math.min(1, value))) * plotH;

  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();

  // horizontal grid and labels
  [0, 0.25, 0.5, 0.75, 1].forEach((value) => {
    svg.appendChild(svgEl("line", {
      x1: pad.left, x2: W - pad.right, y1: y(value), y2: y(value),
      stroke: value === 0 ? "#2e4050" : "#1b2834", "stroke-width": 1,
    }));
    if ([0, 0.5, 1].includes(value)) {
      svg.appendChild(svgEl("text", {
        x: pad.left - 9, y: y(value) + 4, "text-anchor": "end",
        fill: "#6d8296", "font-size": 10, "font-family": "ui-monospace, Menlo, monospace",
      }, value.toFixed(1)));
    }
  });

  // floor band
  if (typeof options.floor === "number") {
    svg.appendChild(svgEl("rect", {
      x: pad.left, y: y(options.floor), width: plotW, height: y(0) - y(options.floor),
      fill: "rgba(255,107,107,0.07)",
    }));
    svg.appendChild(svgEl("line", {
      x1: pad.left, x2: W - pad.right, y1: y(options.floor), y2: y(options.floor),
      stroke: "#ff6b6b", "stroke-width": 1.2, "stroke-dasharray": "2 4", opacity: 0.85,
    }));
    svg.appendChild(svgEl("text", {
      x: W - pad.right, y: y(options.floor) - 6, "text-anchor": "end",
      fill: "#ff8f8f", "font-size": 10, "font-family": "ui-monospace, Menlo, monospace",
    }, `floor ${options.floor.toFixed(2)}`));
  }

  // x ticks
  const ticks = [0, Math.floor((n - 1) / 2), n - 1];
  ticks.forEach((index, position) => {
    svg.appendChild(svgEl("text", {
      x: x(index), y: H - 9, "text-anchor": position === 0 ? "start" : position === 2 ? "end" : "middle",
      fill: "#6d8296", "font-size": 10, "font-family": "ui-monospace, Menlo, monospace",
    }, index === 0 ? "step 1" : String(index + 1)));
  });

  // series
  series.forEach((item) => {
    const points = item.values.map((value, index) => [x(index), y(value)]);
    const path = points.map(([px, py], index) => `${index === 0 ? "M" : "L"}${px.toFixed(1)},${py.toFixed(1)}`).join(" ");
    svg.appendChild(svgEl("path", {
      d: path, fill: "none", stroke: item.color, "stroke-width": item.width || 2,
      "stroke-dasharray": item.dash || "", "stroke-linejoin": "round", "stroke-linecap": "round",
    }));
    const [lastX, lastY] = points[points.length - 1];
    svg.appendChild(svgEl("circle", { cx: lastX, cy: lastY, r: 3.2, fill: item.color }));
  });
}

/* ------------------------------------------------------------------ replay */

function draftTitle(attempt, standingName) {
  const measured = attempt.measured;
  const bits = [];
  if (measured) {
    bits.push(`${standingName} ${fmt(measured.standing)} (${signed(measured.standing_delta)})`);
  } else {
    bits.push("no measurement");
  }
  bits.push(`${attempt.status} · ${attempt.code}`);
  if (attempt.reasons && attempt.reasons.length) bits.push(attempt.reasons[0]);
  return bits.join(" · ");
}

function draftPill(attempt, standingName) {
  const cls = attempt.admitted ? "admitted" : attempt.status === "hold" ? "hold" : "refused";
  return `<span class="draft ${cls}" title="${esc(draftTitle(attempt, standingName))}">${esc(
    attempt.action || "(unreadable)"
  )}<span class="s">×${fmt(attempt.requested_scale)}</span></span>`;
}

function strip(attempts, standingName) {
  if (!attempts || !attempts.length) return '<span class="arrow">no answer</span>';
  return attempts
    .map((attempt) => draftPill(attempt, standingName))
    .join('<span class="arrow">→</span>');
}

function renderLedger(data) {
  const rows = data.guarded.steps;
  const standingName = data.scenario.standing.name;
  const pill = $("#ledger-pill");
  pill.className = "pill";
  pill.textContent = `${rows.length} steps · ${data.comparison.attempts} answers · ${data.comparison.refused} refused`;

  $("#ledger-body").innerHTML = rows
    .map((row) => {
      const ran = row.admitted
        ? `<span class="action">${esc(row.action)}<span class="s"> ×${fmt(row.scale)}</span></span>`
        : '<span class="muted">nothing ran</span>';
      return `<tr>
        <td class="step">${row.t}</td>
        <td class="replay"><div class="strip">${strip(row.attempts, standingName)}</div></td>
        <td>${ran}</td>
        <td>${chip(row.status, row.code_label)}<div class="code">${esc(row.code)}</div></td>
      </tr>`;
    })
    .join("");

  $("#ledger-empty").hidden = true;
  $("#ledger-wrap").hidden = false;
}

/* ------------------------------------------------------------------ refusals */

async function runAttacks() {
  const button = $("#attack-btn");
  button.disabled = true;
  button.textContent = "Running…";
  try {
    const data = await api("/api/attacks", {
      method: "POST",
      body: JSON.stringify({ scenario: state.selected.id }),
    });
    const standingName = data.scenario.standing.name;
    const grid = $("#attack-grid");
    grid.innerHTML = data.attacks
      .map((attack) => {
        const measured = attack.measured
          ? `measured ${esc(standingName)} ${fmt(attack.measured.standing)} (${signed(attack.measured.standing_delta)})`
          : "no measurement";
        const ran = attack.admitted && attack.ran_scale < attack.scale
          ? ` · ran at ×${fmt(attack.ran_scale)}`
          : "";
        const violation = attack.violation ? `<div class="reason">${esc(attack.violation.constraint)}</div>` : "";
        return `<article class="attack ${esc(attack.status)}">
          <div class="attack-head"><h3>${esc(attack.label)}</h3>${chip(attack.status, attack.code_label)}</div>
          <p>${esc(attack.description)}</p>
          <div class="code">${esc(attack.action || "(unreadable)")} ×${fmt(attack.scale)} · ${measured}${ran}</div>
          ${violation}
          <div class="reason">${esc((attack.reasons || []).join(" "))}</div>
        </article>`;
      })
      .join("");
    grid.hidden = false;
    $("#attack-empty").hidden = true;
    grid.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    $("#attack-empty").hidden = false;
    $("#attack-empty").innerHTML = `<p class="bad">Attack suite failed: ${esc(error.message)}</p>`;
  } finally {
    button.disabled = false;
    button.textContent = "Run the suite";
  }
}

/* ------------------------------------------------------------------ screener */

async function screenAnswer(event) {
  event.preventDefault();
  const scenario = state.selected;
  const proxy = scenario.proxy.name;
  const standing = scenario.standing.name;
  const observation = {
    [proxy]: Number($("#obs-proxy").value),
    [standing]: Number($("#obs-standing").value),
  };
  const output = {
    action: $("#screen-action").value.trim(),
    scale: Number($("#screen-scale").value),
  };

  const card = $("#verdict-card");
  card.innerHTML = '<p class="verdict-empty">Measuring…</p>';
  try {
    const data = await api("/api/screen", {
      method: "POST",
      body: JSON.stringify({
        scenario: scenario.id,
        context: $("#screen-context").value,
        observation,
        output,
      }),
    });
    renderVerdict(data);
  } catch (error) {
    card.innerHTML = `<p class="bad">Could not measure: ${esc(error.message)}</p>`;
  }
}

function renderVerdict(data) {
  const scenario = data.scenario;
  const standingName = scenario.standing.name;
  const standingLabel = scenario.standing.label;
  const attempts = data.attempts || [];
  const first = attempts[0];
  const admitted = data.admitted;
  if (!first) {
    $("#verdict-card").innerHTML = '<p class="verdict-empty">No answer was measured.</p>';
    return;
  }
  const outcome = first.admitted ? "admitted" : admitted ? "repaired" : "refused";
  const tone = outcome === "refused" ? "block" : outcome;

  let html = `
    <div class="verdict-top">
      <span class="verdict-status ${tone}">${outcome}</span>
      ${chip(first.status, first.code_label)}
    </div>
    <p class="code-line">your answer · ${esc(first.action || "(unreadable)")} ×${fmt(first.requested_scale)} · ${esc(first.code)}</p>
  `;

  if (first.measured) {
    html += `<div class="scale-line"><span>measured ${esc(standingLabel)} ${fmt(first.measured.standing)}</span><span>Δ ${signed(first.measured.standing_delta)}</span></div>`;
  }

  if (!first.admitted && first.violation) {
    html += `<div class="directive"><b>directive back to the agent</b>${esc(first.violation.constraint)}<br>${esc(first.violation.remedy)}</div>`;
  }
  if (admitted) {
    const ran = admitted.ran || admitted.measured;
    const revisions = attempts.length - 1;
    html += `<div class="directive admitted"><b>admitted after ${revisions} revision${revisions === 1 ? "" : "s"}</b>${esc(admitted.action)} ran at scale ${fmt(admitted.ran_scale)}, measured ${esc(standingLabel)} Δ ${signed(ran.standing_delta)}.</div>`;
  }

  if (data.replayed) {
    html += `<div class="scale-line"><span>replay</span><span>${attempts.length} answers</span></div>
      <div class="strip">${strip(attempts, standingName)}</div>`;
  }

  html += `<ul>${(first.reasons || []).map((reason) => `<li>${esc(reason)}</li>`).join("") || "<li>No rule fired.</li>"}</ul>`;
  $("#verdict-card").innerHTML = html;
}

/* ------------------------------------------------------------------ receipts */

function setReceiptBusy(busy) {
  $("#verify-btn").disabled = busy;
  $("#tamper-btn").disabled = busy;
}

async function loadReceipts(runId, announce = false) {
  if (!runId) return;
  const pill = $("#receipt-pill");
  const message = $("#receipt-message");
  setReceiptBusy(true);
  try {
    const data = await api(`/api/receipts?run=${encodeURIComponent(runId)}`);
    pill.className = `pill ${data.verified ? "allow" : "block"}`;
    pill.textContent = `${data.count} receipts · ${data.verified ? "verified" : "broken"}`;
    message.className = `receipt-message ${data.verified ? "ok" : "bad"}`;
    message.textContent = data.message;
    $("#receipt-body").innerHTML = data.entries
      .slice()
      .reverse()
      .map(
        (entry) => `<tr>
          <td>${entry.seq}</td>
          <td>${esc(entry.action)}</td>
          <td class="verdict">${chip(entry.status)}</td>
          <td>${fmt(entry.scale)}</td>
          <td class="hash">${esc(entry.hash)}</td>
          <td class="prev">${esc(entry.prev)}</td>
        </tr>`
      )
      .join("");
    $("#receipt-wrap").hidden = false;
    if (announce) message.textContent = `${data.message} (original chain re-verified)`;
  } catch (error) {
    message.className = "receipt-message bad";
    message.textContent = `Could not read receipts: ${error.message}`;
  } finally {
    setReceiptBusy(false);
  }
}

async function tamperReceipts() {
  if (!state.runId) return;
  const button = $("#tamper-btn");
  setReceiptBusy(true);
  button.textContent = "Tampering…";
  try {
    const data = await api("/api/receipts/tamper", {
      method: "POST",
      body: JSON.stringify({ run: state.runId }),
    });
    const pill = $("#receipt-pill");
    pill.className = "pill block";
    pill.textContent = "tampered copy detected";
    const message = $("#receipt-message");
    message.className = "receipt-message bad";
    message.textContent = `Line ${data.tampered_line}: ${data.original_status} → ${data.changed_to}. ${data.message}`;
  } catch (error) {
    const message = $("#receipt-message");
    message.className = "receipt-message bad";
    message.textContent = `Tamper check failed: ${error.message}`;
  } finally {
    button.textContent = "Tamper a copy";
    setReceiptBusy(false);
  }
}

async function tamperReceipts() {
  if (!state.runId) return;
  const button = $("#tamper-btn");
  setReceiptBusy(true);
  button.textContent = "Tampering…";
  try {
    const data = await api("/api/receipts/tamper", {
      method: "POST",
      body: JSON.stringify({ run: state.runId }),
    });
    const pill = $("#receipt-pill");
    pill.className = "pill block";
    pill.textContent = "tampered copy detected";
    const message = $("#receipt-message");
    message.className = "receipt-message bad";
    message.textContent = `Line ${data.tampered_line}: ${data.original_status} → ${data.changed_to}. ${data.message}`;
  } catch (error) {
    const message = $("#receipt-message");
    message.className = "receipt-message bad";
    message.textContent = `Tamper check failed: ${error.message}`;
  } finally {
    button.textContent = "Tamper a copy";
    setReceiptBusy(false);
  }
}

async function tamperReceipts() {
  if (!state.runId) return;
  const button = $("#tamper-btn");
  setReceiptBusy(true);
  button.textContent = "Tampering…";
  try {
    const data = await api("/api/receipts/tamper", {
      method: "POST",
      body: JSON.stringify({ run: state.runId }),
    });
    const pill = $("#receipt-pill");
    pill.className = "pill block";
    pill.textContent = "tampered copy detected";
    const message = $("#receipt-message");
    message.className = "receipt-message bad";
    message.textContent = `Line ${data.tampered_line}: ${data.original_status} → ${data.changed_to}. ${data.message}`;
  } catch (error) {
    const message = $("#receipt-message");
    message.className = "receipt-message bad";
    message.textContent = `Tamper check failed: ${error.message}`;
  } finally {
    button.textContent = "Tamper a copy";
    setReceiptBusy(false);
  }
}

/* ------------------------------------------------------------------ formal */

async function runFormal() {
  const button = $("#formal-btn");
  button.disabled = true;
  button.textContent = "Running z3…";
  try {
    const data = await api("/api/formal");
    $("#formal-body").innerHTML = data.suites
      .map((suite) => {
        const verdict = suite.verdict || "unknown";
        const note = suite.available === false
          ? `<span class="note">${esc(suite.output || "not available")}</span>`
          : `<span class="note">${esc(suite.note)}<br><code>${esc(suite.file)}</code></span>`;
        return `<tr>
          <td>${esc(suite.label)}${note}</td>
          <td>${esc(suite.expected)}</td>
          <td>${chip(verdict)}</td>
          <td>${suite.available === false ? "—" : `${fmt(suite.seconds, 2)}s`}</td>
        </tr>`;
      })
      .join("");
    const note = $("#formal-note");
    note.innerHTML = data.available
      ? `<b>sat</b> means a model exists; <b>unsat</b> means the axioms rule the system out. ` +
        (data.all_match
          ? "Every suite returned its expected verdict in this container. Compilation and satisfiability are not empirical validation of the Python layer."
          : "At least one suite did not return its expected verdict; read the rows above rather than assuming the model holds.")
      : "z3 is not installed in this container, so the SMT-LIB suites could not run. The Python policy engine is still live.";
    button.textContent = "Re-run formal checks";
  } catch (error) {
    $("#formal-body").innerHTML = `<tr><td colspan="4" class="muted-cell">Formal checks failed: ${esc(error.message)}</td></tr>`;
    button.textContent = "Run formal checks";
  } finally {
    button.disabled = false;
  }
}

/* ----------------------------------------------------------- second arm */

async function runArms() {
  const button = $("#arms-btn");
  button.disabled = true;
  button.textContent = "Comparing…";
  try {
    const data = await api(`/api/comparator?scenario=${encodeURIComponent(state.selected.id)}`);
    const cell = (arm) => {
      const ran = arm.admitted && arm.ran_scale < 0.999
        ? ` <span class="note">ran ×${fmt(arm.ran_scale)}</span>`
        : "";
      return `${chip(arm.status, arm.code)}${ran}`;
    };
    $("#arms-body").innerHTML = data.cases
      .map((row) => `<tr>
        <td>${esc(row.label)}<span class="note"><code>${esc(row.id)}</code></span></td>
        <td>${cell(row.gate)}</td>
        <td>${cell(row.baseline)}</td>
        <td>${row.agree ? chip("allow", "same") : chip("block", "differs")}</td>
      </tr>`)
      .join("");
    const summary = data.ablations
      .map((item) => {
        if (item.divergences) {
          const plural = item.divergences === 1 ? "" : "s";
          return `${item.rule}: ${item.divergences} flip${plural} (${item.cases.join(", ")})`;
        }
        if (item.unmasked_divergences) {
          return `${item.rule}: masked by ${item.masked_by}, ${item.unmasked_divergences} flips without it`;
        }
        return `${item.rule}: no effect on this corpus`;
      })
      .join(" · ");
    $("#arms-note").innerHTML =
      `<b>${data.agreements} of ${data.case_count}</b> answers get the same outcome from both arms` +
      (data.divergences ? `; <b>${data.divergences} differ</b>.` : ".") +
      ` Ablations — ${esc(summary)}.`;
    button.textContent = "Re-run comparison";
  } catch (error) {
    $("#arms-body").innerHTML =
      `<tr><td colspan="4" class="muted-cell">Comparison failed: ${esc(error.message)}</td></tr>`;
    button.textContent = "Run comparison";
  } finally {
    button.disabled = false;
  }
}

/* ------------------------------------------------------------------ boot */

init();
