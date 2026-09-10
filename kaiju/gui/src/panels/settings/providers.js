import { renderAuxiliaryModelConfig } from "./auxiliary.js";
import { renderMainModelPicker } from "./models.js";
import { escapeHtml } from "./shared.js";

function providerStatusTone(provider) {
  if (provider.is_current) return "is-current";
  if (provider.connected) return "is-connected";
  return "is-disconnected";
}

function providerStatusLabel(provider) {
  if (provider.is_current) return "Current";
  if (provider.connected) return "Connected";
  return "Disconnected";
}

function providerModelLabel(provider) {
  if (provider.total_models) {
    return `${provider.total_models} model${provider.total_models === 1 ? "" : "s"}`;
  }
  return provider.available_for_selection ? "Ready to browse" : "Click to load models";
}

function renderProviderCards(modelState) {
  const providers = modelState.providers ?? [];
  return `
    <section class="provider-card-stage">
      <header class="settings-group-head">
        <div>
          <p class="panel-eyebrow">Providers</p>
          <h2>Provider Status</h2>
        </div>
        <p>Browse every known provider, see which ones are connected right now, and choose which catalog to browse in the model picker.</p>
      </header>

      <div class="provider-card-grid">
        ${providers.length ? providers.map((provider) => `
          <button
            type="button"
            class="provider-card ${providerStatusTone(provider)} ${modelState.selectedProvider === provider.id ? "is-selected" : ""}"
            data-role="select-model-provider"
            data-provider-id="${escapeHtml(provider.id)}"
            aria-pressed="${modelState.selectedProvider === provider.id ? "true" : "false"}"
          >
            <div class="provider-card-head">
              <strong>${escapeHtml(provider.name)}</strong>
              <span class="provider-card-pill ${providerStatusTone(provider)}">${escapeHtml(providerStatusLabel(provider))}</span>
            </div>
            <p>${escapeHtml(provider.summary || "Provider model catalog")}</p>
            <div class="provider-card-meta">
              <span>${escapeHtml(provider.id)}</span>
              <span>${escapeHtml(providerModelLabel(provider))}</span>
            </div>
            <span class="provider-card-action">${modelState.selectedProvider === provider.id ? "Selected - model list below" : "Browse models"}</span>
          </button>
        `).join("") : `
          <article class="provider-empty-card">
            <strong>No providers loaded</strong>
            <p>The model service did not return a provider catalog. Refresh settings after the auth service starts.</p>
            <div class="provider-empty-actions">
              <button type="button" class="auth-secondary-button" data-role="reload-settings">Refresh Settings</button>
            </div>
          </article>
        `}
      </div>
    </section>
  `;
}

export const providersPanel = {
  id: "providers",
  title: "Providers",
  summary: "Provider status, main model switching, and auxiliary task model routing.",
  sectionKeys: ["model", "providers", "auxiliary"],
  render({ modelState }) {
    const modelError = modelState.error
      ? `<article class="provider-error-card"><strong>Model service issue</strong><p>${escapeHtml(modelState.error)}</p></article>`
      : "";

    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Phase 9C</p>
        <h2>Provider and Model Management</h2>
        <p>Replace the old <code>caspian model</code> flow with visual provider cards, one-click model switching, and dedicated auxiliary task routing controls.</p>
      </section>
      ${modelError}
      ${renderProviderCards(modelState)}
      ${renderMainModelPicker(modelState)}
      ${renderAuxiliaryModelConfig(modelState)}
    `;
  },
};
