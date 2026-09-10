import { emptyState, escapeHtml, formatNumber, getReport, jsonPreview, metricGrid, normalizeList } from "./panel-kit.js";

function renderComponents(plan) {
  const rows = normalizeList(plan?.components);
  if (!rows.length) return emptyState("No product components planned yet.");
  return `
    <div class="advanced-component-list">
      ${rows.map((component, index) => `
        <article class="advanced-component">
          <span>${String(index + 1).padStart(2, "0")}</span>
          <div>
            <strong>${escapeHtml(component.name || component.id)}</strong>
            <p>${escapeHtml(component.role || component.geometry || "component")}</p>
          </div>
          <em>${escapeHtml(component.geometry || "shape")}</em>
        </article>
      `).join("")}
    </div>
  `;
}

function renderValidation(validation) {
  if (!validation || !Object.keys(validation).length) return emptyState("Validation will appear after Build or Validate.");
  const checks = normalizeList(validation.checks);
  return `
    ${metricGrid([
      { label: "Status", value: validation.passed ? "pass" : "review" },
      { label: "Score", value: `${formatNumber((validation.score || 0) * 100, 0)}%` },
      { label: "Warnings", value: normalizeList(validation.warnings).length },
    ])}
    <div class="advanced-check-list">
      ${checks.map((check) => `
        <span data-pass="${check.passed ? "yes" : "no"}">
          <b>${escapeHtml(check.name)}</b>
          <em>${escapeHtml(check.value ?? "")}</em>
        </span>
      `).join("")}
    </div>
    ${normalizeList(validation.warnings).length ? `<div class="advanced-warning">${normalizeList(validation.warnings).map(escapeHtml).join("<br>")}</div>` : ""}
  `;
}

export function createProductBuilderPanel(container, callbacks = {}) {
  container.innerHTML = `
    <section class="product-builder-panel advanced-panel">
      <div class="panel-header">
        <div>
          <p class="panel-eyebrow">Phase 7 Product AI</p>
          <h2>Natural-Language Product Builder</h2>
        </div>
        <span class="badge" data-role="builder-status">ready</span>
      </div>
      <div class="advanced-builder-grid">
        <form class="advanced-builder-form" data-role="builder-form">
          <label>
            <span>Product prompt</span>
            <textarea name="prompt" rows="5">Build a lightweight bracket with 4 mounting holes that survives 2200 N and can be validated with FEA.</textarea>
          </label>
          <label>
            <span>Iteration feedback</span>
            <input name="feedback" value="Make it lighter but keep the mounting pattern stiff.">
          </label>
          <div class="advanced-actions">
            <button type="submit" class="ghost-button primary">Plan Product</button>
            <button type="button" class="ghost-button" data-role="build">Build Product</button>
            <button type="button" class="ghost-button" data-role="validate">Validate</button>
            <button type="button" class="ghost-button" data-role="iterate">Iterate</button>
          </div>
        </form>
        <article class="analysis-card">
          <h4>Product Summary</h4>
          <div data-role="summary"></div>
        </article>
      </div>
      <div class="advanced-two-up">
        <article class="analysis-card">
          <h4>Components</h4>
          <div data-role="components"></div>
        </article>
        <article class="analysis-card">
          <h4>Validation</h4>
          <div data-role="validation"></div>
        </article>
      </div>
      <details class="panel-json-details">
        <summary>Product payload</summary>
        <div data-role="raw"></div>
      </details>
    </section>
  `;

  const form = container.querySelector("[data-role='builder-form']");
  const statusEl = container.querySelector("[data-role='builder-status']");
  const summaryEl = container.querySelector("[data-role='summary']");
  const componentsEl = container.querySelector("[data-role='components']");
  const validationEl = container.querySelector("[data-role='validation']");
  const rawEl = container.querySelector("[data-role='raw']");

  function prompt() {
    return String(form.prompt.value || "").trim();
  }

  function feedback() {
    return String(form.feedback.value || "").trim();
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    callbacks.onPlan?.(prompt());
  });
  container.querySelector("[data-role='build']").addEventListener("click", () => callbacks.onBuild?.(prompt()));
  container.querySelector("[data-role='validate']").addEventListener("click", () => callbacks.onValidate?.());
  container.querySelector("[data-role='iterate']").addEventListener("click", () => callbacks.onIterate?.(feedback()));

  return {
    update(state) {
      const report = getReport(state, "productBuilderResult");
      const plan = report.plan || report.assembly?.plan || {};
      const assembly = report.assembly || {};
      const validation = report.validation || assembly.validation || {};
      statusEl.textContent = report.action || "ready";
      summaryEl.innerHTML = metricGrid([
        { label: "Title", value: plan.title || assembly.title || "No product" },
        { label: "Components", value: normalizeList(plan.components || assembly.components).length },
        { label: "Constraints", value: normalizeList(plan.constraints || assembly.constraints).length },
        { label: "Action", value: report.action || "idle" },
      ]);
      componentsEl.innerHTML = renderComponents(plan.components?.length ? plan : { components: assembly.components || [] });
      validationEl.innerHTML = renderValidation(validation);
      rawEl.innerHTML = jsonPreview(report);
    }
  };
}

