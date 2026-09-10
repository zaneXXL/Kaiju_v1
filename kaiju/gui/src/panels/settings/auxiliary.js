import { escapeHtml } from "./shared.js";

function providerOptions(modelState, selectedProvider) {
  return (modelState.auxiliaryProviders ?? [])
    .map((provider) => {
      const selected = provider.id === selectedProvider ? "selected" : "";
      const suffix = provider.id === "auto"
        ? ""
        : provider.connected
          ? " - connected"
          : " - disconnected";
      return `<option value="${escapeHtml(provider.id)}" ${selected}>${escapeHtml(provider.name)}${escapeHtml(suffix)}</option>`;
    })
    .join("");
}

function datalistOptions(modelState, providerId) {
  const ids = modelState.providerModelMap?.[providerId] ?? [];
  return ids.map((modelId) => `<option value="${escapeHtml(modelId)}"></option>`).join("");
}

export function renderAuxiliaryModelConfig(modelState) {
  const tasks = modelState.auxiliaryTasks ?? [];

  return `
    <section class="provider-aux-stage">
      <header class="settings-group-head">
        <div>
          <p class="panel-eyebrow">Side Tasks</p>
          <h2>Auxiliary Model Routing</h2>
        </div>
        <p>These assignments control vision, compression, approvals, and the other lightweight helper tasks that support the main agent loop.</p>
      </header>

      <div class="provider-aux-actions">
        <button type="button" class="auth-secondary-button" data-role="aux-reset-all">Reset All To Auto</button>
      </div>

      <div class="provider-aux-grid">
        ${tasks.map((task) => {
          const draft = modelState.auxiliaryDrafts?.[task.task] ?? { provider: task.provider, model: task.model, base_url: task.base_url || "" };
          const providerId = draft.provider || "auto";
          const listId = `aux-models-${task.task}`;
          const currentLabel = task.provider === "auto"
            ? `Auto - ${task.model || "inherits main model"}`
            : `${task.provider}${task.model ? ` - ${task.model}` : ""}`;
          return `
            <article class="provider-aux-card">
              <div class="provider-aux-head">
                <div>
                  <strong>${escapeHtml(task.label)}</strong>
                  <p>${escapeHtml(task.description)}</p>
                </div>
                <span class="provider-aux-current">${escapeHtml(currentLabel)}</span>
              </div>

              <div class="provider-aux-fields">
                <label class="settings-field">
                  <span class="settings-field-label">Provider</span>
                  <select data-role="aux-provider" data-aux-task="${escapeHtml(task.task)}">
                    ${providerOptions(modelState, providerId)}
                  </select>
                </label>

                <label class="settings-field">
                  <span class="settings-field-label">Model</span>
                  <input
                    type="text"
                    value="${escapeHtml(draft.model || "")}"
                    placeholder="${providerId === "auto" ? "Optional override while on auto" : "Model id"}"
                    list="${escapeHtml(listId)}"
                    data-role="aux-model"
                    data-aux-task="${escapeHtml(task.task)}"
                  />
                  <datalist id="${escapeHtml(listId)}">
                    ${datalistOptions(modelState, providerId)}
                  </datalist>
                </label>
              </div>

              <div class="provider-aux-foot">
                <small>${escapeHtml((task.available_models ?? []).length)} suggested model ids available for the current provider context.</small>
                <button type="button" class="auth-primary-button" data-role="aux-save" data-aux-task="${escapeHtml(task.task)}">Save Task</button>
              </div>
            </article>
          `;
        }).join("")}
      </div>
    </section>
  `;
}
