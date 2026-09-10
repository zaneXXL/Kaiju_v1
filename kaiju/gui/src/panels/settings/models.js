import { escapeHtml } from "./shared.js";

function currentProviderLabel(modelState) {
  return modelState.current?.provider_name || modelState.current?.provider || "Unassigned";
}

export function renderMainModelPicker(modelState) {
  const selectedProvider = modelState.providers.find((provider) => provider.id === modelState.selectedProvider) ?? null;
  const sourceModels = modelState.allAvailableModels ?? [];
  const query = modelState.search ?? "";
  const queryLower = query.trim().toLowerCase();
  const allModels = queryLower
    ? sourceModels.filter((modelId) => modelId.toLowerCase().includes(queryLower))
    : sourceModels;
  const modelCountLabel = selectedProvider
    ? `${allModels.length} of ${selectedProvider.total_models || sourceModels.length} model${(selectedProvider.total_models || sourceModels.length) === 1 ? "" : "s"}`
    : "No provider selected";

  return `
    <section class="provider-model-stage">
      <header class="settings-group-head">
        <div>
          <p class="panel-eyebrow">Main Runtime</p>
          <h2>Model Picker</h2>
        </div>
        <p>Switch the default provider and model used by new Kaiju and Caspian sessions. The current runtime is <strong>${escapeHtml(currentProviderLabel(modelState))}</strong>.</p>
      </header>

      <div class="provider-model-toolbar">
        <label class="provider-search">
          <span>Filter models</span>
          <input
            type="search"
            value="${escapeHtml(query)}"
            placeholder="Search model ids..."
            data-role="model-search"
          />
        </label>
        <div class="provider-model-meta">
          <span>${escapeHtml(modelCountLabel)}</span>
          <strong>${escapeHtml(selectedProvider?.name || "Select a provider card")}</strong>
        </div>
      </div>

      <div class="provider-model-list">
        ${selectedProvider && !selectedProvider.available_for_selection ? `
          <article class="provider-empty-card">
            <strong>No catalog available yet</strong>
            <p>This provider did not publish a model list to Kaiju yet. Link its key or OAuth session on the Auth page, then return here to load its live catalog.</p>
            <div class="provider-empty-actions">
              <button type="button" class="auth-primary-button" data-role="go-auth">Set Provider In Auth</button>
            </div>
          </article>
        ` : ""}
        ${!selectedProvider ? `
          <article class="provider-empty-card">
            <strong>No provider selected</strong>
            <p>Choose a provider card above to browse and switch models.</p>
          </article>
        ` : ""}
        ${selectedProvider && selectedProvider.available_for_selection && allModels.length === 0 ? `
          <article class="provider-empty-card">
            <strong>No models returned</strong>
            <p>Clear the filter or choose another provider card. Kaiju can switch to any model listed here.</p>
          </article>
        ` : ""}
        ${selectedProvider && selectedProvider.available_for_selection ? allModels.map((modelId) => `
          <article class="provider-model-row ${modelState.current?.provider === selectedProvider.id && modelState.current?.model === modelId ? "is-current" : ""}">
            <div>
              <strong>${escapeHtml(modelId)}</strong>
              <small>${escapeHtml(selectedProvider.name)} - ${escapeHtml(selectedProvider.source || "provider catalog")}</small>
            </div>
            <button
              type="button"
              class="${modelState.current?.provider === selectedProvider.id && modelState.current?.model === modelId ? "auth-secondary-button" : "auth-primary-button"}"
              data-model-switch-provider="${escapeHtml(selectedProvider.id)}"
              data-model-switch-model="${escapeHtml(modelId)}"
            >
              ${modelState.current?.provider === selectedProvider.id && modelState.current?.model === modelId ? "Current" : "Use Model"}
            </button>
          </article>
        `).join("") : ""}
      </div>
    </section>
  `;
}
