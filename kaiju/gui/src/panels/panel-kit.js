export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function getSelectedObject(state) {
  return state?.selectedId ? state.objects?.[state.selectedId] ?? null : null;
}

export function getReport(state, key) {
  const report = state?.reports?.[key];
  return report?.result ?? report ?? {};
}

export function readField(container, name, fallback = "") {
  const field = container.querySelector(`[name="${name}"]`);
  if (!field) return fallback;
  if (field.type === "checkbox") return field.checked;
  if (field.type === "number" || field.type === "range") return Number(field.value);
  return String(field.value ?? "").trim() || fallback;
}

export function formatNumber(value, digits = 2) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "n/a";
  return numeric.toLocaleString(undefined, { maximumFractionDigits: digits });
}

export function metricGrid(items) {
  return `
    <div class="panel-metric-grid">
      ${items.map((item) => `
        <article class="panel-metric">
          <span>${escapeHtml(item.label)}</span>
          <strong>${escapeHtml(item.value)}</strong>
          ${item.note ? `<em>${escapeHtml(item.note)}</em>` : ""}
        </article>
      `).join("")}
    </div>
  `;
}

export function sparkBars(values, options = {}) {
  const nums = values.map((value) => Number(value)).filter(Number.isFinite);
  const max = Math.max(...nums.map((value) => Math.abs(value)), 1);
  const labels = options.labels ?? [];
  return `
    <div class="panel-spark-bars" aria-label="${escapeHtml(options.label ?? "chart")}">
      ${nums.map((value, index) => `
        <span style="--h:${Math.max(8, Math.abs(value) / max * 100).toFixed(1)}%" title="${escapeHtml(labels[index] ?? value)}">
          <i>${escapeHtml(labels[index] ?? index + 1)}</i>
        </span>
      `).join("")}
    </div>
  `;
}

export function progressBar(value, max = 1, label = "") {
  const numeric = Number(value);
  const upper = Number(max) || 1;
  const pct = Number.isFinite(numeric) ? Math.max(0, Math.min(100, numeric / upper * 100)) : 0;
  return `
    <div class="panel-progress">
      <div><span>${escapeHtml(label)}</span><strong>${pct.toFixed(0)}%</strong></div>
      <em style="width:${pct.toFixed(1)}%"></em>
    </div>
  `;
}

export function jsonPreview(value) {
  return `<pre class="panel-json">${escapeHtml(JSON.stringify(value ?? {}, null, 2))}</pre>`;
}

export function resultSummary(report, fallback = "Waiting for live data from the orchestrator.") {
  return escapeHtml(report?.summary || report?.message || report?.note || report?.error || fallback);
}

export function emptyState(message) {
  return `<div class="empty-state">${escapeHtml(message)}</div>`;
}

export function panelHeader(eyebrow, title, badge = "Phase 5") {
  return `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">${escapeHtml(eyebrow)}</p>
        <h2>${escapeHtml(title)}</h2>
      </div>
      <span class="badge">${escapeHtml(badge)}</span>
    </div>
  `;
}

export function imageSource(report) {
  const b64 = report?.image_b64 || report?.image_base64 || report?.data?.image_b64 || "";
  if (!b64) return "";
  const mime = report?.mime_type || "image/png";
  return b64.startsWith("data:") ? b64 : `data:${mime};base64,${b64}`;
}

export function normalizeList(value, keys = []) {
  if (Array.isArray(value)) return value;
  for (const key of keys) {
    if (Array.isArray(value?.[key])) return value[key];
  }
  return [];
}

export function dispatchSelected(callback, state, extra = {}) {
  const selected = getSelectedObject(state);
  callback?.({ shapeId: selected?.objectId || state?.selectedId || "", ...extra });
}
