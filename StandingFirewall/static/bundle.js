/* The archive panel: the RICA integrated-state bundle, indexed in place.
   Vanilla JS, no dependencies. Uses $, esc and api from app.js. */

const bundleState = { data: null, loading: false };

const bundleBytes = (value) => {
  const size = Number(value);
  if (!Number.isFinite(size)) return "—";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
};

const bundleNum = (value) => Number(value || 0).toLocaleString("en-US");

/* ------------------------------------------------------------------ load */

async function loadBundle() {
  if (bundleState.loading) return;
  const pill = $("#bundle-pill");
  const button = $("#bundle-btn");
  bundleState.loading = true;
  button.disabled = true;
  button.textContent = "Indexing…";
  if (pill) {
    pill.className = "pill";
    pill.textContent = "opening the nested archives…";
  }
  try {
    const data = await api("/api/archive");
    bundleState.data = data;
    renderBundle(data);
    button.textContent = "Re-index";
  } catch (error) {
    $("#bundle-chain").innerHTML =
      `<tr><td colspan="5" class="muted-cell">Could not index the bundle: ${esc(error.message)}</td></tr>`;
    button.textContent = "Index the bundle";
  } finally {
    bundleState.loading = false;
    button.disabled = false;
  }
}

/* ---------------------------------------------------------------- render */

function renderBundle(data) {
  const { bundle, verification, checkpoints, obligations, comparator } = data;
  const pill = $("#bundle-pill");
  pill.className = `pill ${verification.verified ? "allow" : "block"}`;
  pill.textContent = verification.verified
    ? `${bundleNum(bundle.files)} files · every digest matches`
    : `${bundleNum(bundle.files)} files · ${verification.failures} digest${verification.failures === 1 ? "" : "s"} differ`;

  $("#bundle-stats").hidden = false;
  $("#bundle-stats").innerHTML = [
    ["Files in the bundle", bundleNum(bundle.files), `${bundleNum(bundle.archives)} archives, ${bundle.depth} levels deep`],
    ["Checkpoints", bundleNum(checkpoints.length), "replay 059 back to the connected state 050"],
    ["Published digests", bundleNum(verification.checked), "recomputed from the archived bytes"],
    [
      "Integrity",
      verification.verified ? "all match" : `${verification.failures} differ`,
      verification.verified ? "every manifest agrees with its archive" : "named below, not corrected",
    ],
  ]
    .map(
      ([label, value, note]) => `<div class="bundle-stat">
        <span class="bundle-stat-label">${esc(label)}</span>
        <b class="${label === "Integrity" && !verification.verified ? "bad" : ""}">${esc(value)}</b>
        <span class="bundle-stat-note">${esc(note)}</span>
      </div>`
    )
    .join("");

  $("#bundle-chain").innerHTML = checkpoints
    .map((item) => {
      const digests = item.checked
        ? `${bundleNum(item.checked)}${item.failures ? ` · <span class="bad">${item.failures} failed</span>` : ""}`
        : '<span class="dash">—</span>';
      const status = item.status
        ? `<span class="mono ${String(item.status).startsWith("PASS") ? "ok" : "bad"}">${esc(item.status)}</span>`
        : '<span class="dash">—</span>';
      return `<tr>
        <td>${esc(item.name)}<span class="note">${bundleBytes(item.bytes)} unpacked</span></td>
        <td class="mono">${esc(item.cycle || "—")}</td>
        <td>${status}</td>
        <td>${bundleNum(item.files)}</td>
        <td>${digests}</td>
      </tr>`;
    })
    .join("");

  const discrepancies = verification.discrepancies;
  $("#bundle-discrepancies").hidden = discrepancies.length === 0;
  $("#bundle-discrepancy-body").innerHTML = discrepancies
    .map(
      (item) => `<tr>
        <td>${esc(item.archive.split("/").slice(-1)[0])}<span class="note">${esc(item.archive)}</span></td>
        <td class="mono">${esc(item.manifest)}</td>
        <td class="mono">${esc(item.entry)}</td>
        <td>${esc(item.problem)}</td>
      </tr>`
    )
    .join("");

  $("#obligation-count").textContent = obligations.length ? `${obligations.length} open` : "";
  $("#bundle-obligations").innerHTML = obligations.length
    ? obligations
        .map(
          (row) => `<tr>
            <td>${esc(row.obligation)}</td>
            <td>${chip(String(row.status).toLowerCase(), row.status)}</td>
            <td>${esc(row.closure)}</td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="3" class="muted-cell">The tally in this bundle has no open rows.</td></tr>';

  renderComparator(comparator);
  renderPriorArt(data.prior_art || []);
  renderExtras(data);
  renderTree(data.tree);
}

function renderComparator(comparator) {
  const target = $("#bundle-comparator");
  if (!comparator) {
    target.innerHTML = '<p class="muted">The newest receipt carries no comparative outcome.</p>';
    return;
  }
  const outcome = comparator.outcome || {};
  const cases = comparator.cases || [];
  const tests = Object.entries(comparator.tests || {});
  target.innerHTML = `
    <p><b>${esc(comparator.cycle || "replay 059")}</b> · ${esc(comparator.status || "")}</p>
    <p class="bundle-claim">${esc(outcome.claim || "no claim recorded")}</p>
    <p class="muted">${esc(String(outcome.same ?? "—"))} of ${esc(String(comparator.case_count ?? "—"))} cases
      reach the same admission decision as the matched strong baseline;
      <b>${esc(String(outcome.different ?? "—"))}</b> differ.
      ${esc(String(outcome.transition_traces ?? "—"))} cases add a transition trace.</p>
    <details class="bundle-details">
      <summary>The ${cases.length} cases</summary>
      <div class="table-wrap">
        <table class="formal bundle-table">
          <thead><tr><th scope="col">Case</th><th scope="col">Decision</th><th scope="col">Reasons</th></tr></thead>
          <tbody>
            ${cases
              .map(
                (row) => `<tr>
                  <td>${esc(row.id)}</td>
                  <td class="mono">${esc(row.decision || "—")}</td>
                  <td class="mono">${esc((row.reasons || []).join(", ") || "—")}</td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
  `;
  const details = document.createElement("details");
  details.className = "prompt-box";
  details.innerHTML = `<summary>Tests recorded and the receipt's own limits</summary>
    <div class="bundle-note">
      <p>${tests
        .map(([name, verdict]) => `${esc(name)}: <b>${esc(verdict)}</b>`)
        .join(" · ") || "no tests recorded"}</p>
      <ul>${(comparator.limitations || []).map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
    </div>`;
  target.appendChild(details);
}

function renderPriorArt(references) {
  const list = $("#bundle-prior-art");
  list.innerHTML = references.length
    ? references
        .map(
          (item) =>
            `<li><a href="${esc(item.url)}" target="_blank" rel="noreferrer noopener">${esc(item.label)}</a></li>`
        )
        .join("")
    : '<li class="muted">No prior-art references in this bundle.</li>';
}

function renderExtras(data) {
  const patent = data.patent;
  $("#bundle-patent").innerHTML = patent && patent.excerpts.length
    ? `<h4>Patent source excerpts</h4>
       <ol class="bundle-excerpts">
         ${patent.excerpts
           .map(
             (item) => `<li><span class="bundle-para">¶${esc(item.paragraph)}</span>${esc(item.text)}</li>`
           )
           .join("")}
       </ol>`
    : "";

  $("#bundle-translator").innerHTML = data.translator.length
    ? `<h4>Translator obligations</h4>
       <ul class="bundle-list">
         ${data.translator
           .map(
             (row) => `<li>${chip(String(row.status).toLowerCase(), row.status)}
               <b>${esc(row.id)}</b> ${esc(row.name)}</li>`
           )
           .join("")}
       </ul>`
    : "";

  $("#bundle-preserved").innerHTML = data.preserved.length
    ? `<h4>Preserved archives (${data.preserved.length})</h4>
       <ul class="bundle-list bundle-preserved">
         ${data.preserved
           .map((row) => {
             const state = row.failures
               ? `<span class="bad">${row.failures} failed</span>`
               : row.checked
                 ? '<span class="ok">verified</span>'
                 : '<span class="muted">no manifest</span>';
             return `<li><span class="mono">${esc(row.name)}</span>
               <span class="muted">${bundleNum(row.files)} files</span> ${state}</li>`;
           })
           .join("")}
       </ul>`
    : "";
}

/* ------------------------------------------------------------------ tree */

function renderTree(root) {
  const list = $("#bundle-tree");
  list.replaceChildren();
  (root.children || []).forEach((node) => list.appendChild(treeItem(node)));
}

function treeItem(node) {
  const item = document.createElement("li");
  const hasChildren = Array.isArray(node.children) && node.children.length > 0;
  const button = document.createElement("button");
  button.type = "button";
  button.className = hasChildren ? "tree-toggle" : "tree-file";
  const meta = hasChildren
    ? `${node.kind === "archive" ? "archive · " : ""}${bundleNum(node.files)} files`
    : bundleBytes(node.size);
  button.innerHTML =
    `<span class="tree-name">${esc(node.name)}</span><span class="tree-meta">${esc(meta)}</span>`;
  item.appendChild(button);

  if (hasChildren) {
    const branch = document.createElement("ul");
    branch.hidden = true;
    let filled = false;
    button.addEventListener("click", () => {
      if (!filled) {
        node.children.forEach((child) => branch.appendChild(treeItem(child)));
        filled = true;
      }
      branch.hidden = !branch.hidden;
      button.classList.toggle("open", !branch.hidden);
    });
    item.appendChild(branch);
  } else {
    button.addEventListener("click", () => openEntry(node, button));
  }
  return item;
}

async function openEntry(node, button) {
  const head = $("#bundle-view-head");
  const view = $("#bundle-view");
  $$("#bundle-tree .tree-file").forEach((element) => element.classList.remove("selected"));
  button.classList.add("selected");
  head.textContent = `reading ${node.name}…`;
  view.textContent = "";
  try {
    const data = await api(`/api/archive/file?id=${encodeURIComponent(node.id)}`);
    head.innerHTML = `<b>${esc(data.name)}</b>
      <span class="note">${esc(data.path)} · ${bundleBytes(data.size)}
      · <code>${esc((data.sha256 || "").slice(0, 16))}…</code></span>`;
    if (data.content === null || data.content === undefined) {
      view.textContent = data.note || "No text to show for this entry.";
    } else {
      view.textContent = data.content + (data.truncated ? "\n\n… truncated for display" : "");
    }
  } catch (error) {
    head.textContent = `Could not read ${node.name}`;
    view.textContent = error.message;
  }
}

/* ------------------------------------------------------------------ boot */

if ($("#bundle-btn")) {
  $("#bundle-btn").addEventListener("click", loadBundle);
  const panel = $("#bundle");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting) && !bundleState.data) {
        observer.disconnect();
        loadBundle();
      }
    }, { rootMargin: "200px" });
    observer.observe(panel);
  }
}
