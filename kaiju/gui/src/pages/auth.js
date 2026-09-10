import {
  cancelAuthSession,
  fetchAuthEnv,
  fetchAuthProviders,
  fetchAuthSession,
  fetchAuthStatus,
  logoutProvider,
  saveApiKey,
  startLogin,
} from "../services/auth-client.js";
import { fetchAvailableModels, switchModel } from "../services/model-client.js";

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function providerFlowLabel(provider) {
  if (!provider) return "";
  const flow = normalizedFlow(provider);
  if (flow === "device_code") return "OAuth Device Code";
  if (flow === "api_key") return "API Key";
  if (flow === "environment") return "Local Environment";
  return "Manual / External";
}

function normalizedFlow(provider) {
  return String(provider?.flow || "")
    .trim()
    .toLowerCase()
    .replaceAll("-", "_");
}

function providerStatusClass(provider) {
  const status = provider?.status ?? {};
  if (status.logged_in || status.configured) return "online";
  if (provider?.supports_web_login) return "ready";
  return "manual";
}

function providerEnvRows(provider, envSnapshot) {
  if (!provider) return "";
  const rows = [];
  for (const key of provider.api_key_env_keys ?? []) {
    const item = envSnapshot?.keys?.[key];
    rows.push(
      `<li><span>${escapeHtml(key)}</span><strong data-state="${item?.set ? "set" : "unset"}">${item?.set ? item.source : "unset"}</strong></li>`
    );
  }
  if (provider.base_url_env_key) {
    const item = envSnapshot?.keys?.[provider.base_url_env_key];
    rows.push(
      `<li><span>${escapeHtml(provider.base_url_env_key)}</span><strong data-state="${item?.set ? "set" : "unset"}">${item?.set ? item.source : "optional"}</strong></li>`
    );
  }
  return rows.join("");
}

export function renderAuthPage(container, options = {}) {
  let disposed = false;
  const state = {
    status: null,
    providers: [],
    env: null,
    selectedId: "openrouter",
    session: null,
    busy: false,
    error: "",
    notice: "",
    pollTimer: 0,
    redirectTimer: 0,
    model: {
      providerId: "",
      current: null,
      models: [],
      selected: "",
      loading: false,
      error: "",
      requestToken: 0,
    },
  };

  function selectedProvider() {
    return state.providers.find((provider) => provider.id === state.selectedId) ?? state.providers[0] ?? null;
  }

  function clearTimers() {
    window.clearInterval(state.pollTimer);
    window.clearTimeout(state.redirectTimer);
    state.pollTimer = 0;
    state.redirectTimer = 0;
  }

  function scheduleWorkspaceOpen() {
    if (disposed) return;
    if (!options.onAuthenticated) return;
    if (state.redirectTimer) return;
    state.redirectTimer = window.setTimeout(() => options.onAuthenticated(state.status), 900);
  }

  function scrollToProviderSetup(focusFirstField = false) {
    window.requestAnimationFrame(() => {
      const target = container.querySelector("[data-role='provider-setup-panel']");
      if (!target) return;
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      if (focusFirstField) {
        window.setTimeout(() => {
          const firstField = target.querySelector("input[name='api_key'], [data-role='auth-model-select']");
          firstField?.focus?.({ preventScroll: true });
        }, 320);
      }
    });
  }

  function selectedModelFor(provider) {
    if (!provider || state.model.providerId !== provider.id) return "";
    return state.model.selected || state.model.models[0] || "";
  }

  function renderModelPicker(provider) {
    if (!provider) return "";
    const isLoadedProvider = state.model.providerId === provider.id;
    const models = isLoadedProvider ? state.model.models : [];
    const selectedModel = selectedModelFor(provider);
    const current = state.model.current ?? {};
    const isCurrentProvider = current.provider === provider.id;
    const currentLabel = current.model
      ? `${current.provider_name || current.provider || "Current"} / ${current.model}`
      : "No active model selected yet";
    const statusCopy = state.model.loading
      ? "Loading model catalog..."
      : state.model.error
        ? state.model.error
        : models.length
          ? `${models.length} model${models.length === 1 ? "" : "s"} ready to choose.`
          : "Load this provider's model list, then choose the exact AI model you want.";

    return `
      <div class="auth-model-picker">
        <div class="auth-model-picker-head">
          <div>
            <p class="panel-eyebrow">Model Choice</p>
            <h4>Choose ${escapeHtml(provider.name)} model</h4>
          </div>
          <span class="auth-model-current">${escapeHtml(isCurrentProvider ? "Current Provider" : "Provider Catalog")}</span>
        </div>
        <p class="auth-model-status ${state.model.error ? "is-error" : ""}">${escapeHtml(statusCopy)}</p>
        <label class="auth-model-select-wrap">
          <span>AI model</span>
          <select data-role="auth-model-select" ${state.model.loading || !models.length ? "disabled" : ""}>
            ${models.length ? models.map((modelId) => `
              <option value="${escapeHtml(modelId)}" ${modelId === selectedModel ? "selected" : ""}>${escapeHtml(modelId)}</option>
            `).join("") : `<option value="">No models loaded</option>`}
          </select>
        </label>
        <div class="auth-model-actions">
          <button type="button" class="auth-primary-button" data-role="save-provider-model" ${state.model.loading || !selectedModel ? "disabled" : ""}>Use This Model</button>
          <button type="button" class="auth-secondary-button" data-role="reload-provider-models" ${state.model.loading ? "disabled" : ""}>Load Models</button>
          <button type="button" class="auth-secondary-button" data-role="go-settings">Full Picker</button>
        </div>
        <small class="auth-model-foot">Active runtime: ${escapeHtml(currentLabel)}</small>
      </div>
    `;
  }

  function render() {
    if (disposed) return;
    const provider = selectedProvider();
    const providerFlow = normalizedFlow(provider);
    const authStatus = state.status ?? { authenticated: false };
    const linkedProviderName = authStatus.active_provider_name || authStatus.active_provider || "No provider";
    const session = state.session && state.session.provider === provider?.id ? state.session : null;
    const sessionPending = session && session.status === "pending";
    const sessionTerminal = session && session.status && session.status !== "pending";
    const canSaveKey = providerFlow === "api_key";
    const canStartDeviceCode = providerFlow === "device_code";
    const envRows = providerEnvRows(provider, state.env);
    const verificationUrl = session?.verification_url || "";
    const qrUrl = verificationUrl
      ? `https://api.qrserver.com/v1/create-qr-code/?size=180x180&data=${encodeURIComponent(verificationUrl)}`
      : "";

    container.innerHTML = `
      <div class="auth-shell">
        <section class="auth-hero">
          <div class="auth-brand">
            <div class="auth-brand-mark">K</div>
            <div>
              <p class="auth-kicker">Phase 9A</p>
              <h1>KAIJU Authentication</h1>
              <p class="auth-subtitle">Link a model provider before entering the LCEM workspace. This replaces the old Caspian setup, auth, and login terminal flow.</p>
            </div>
          </div>

          <div class="auth-progress">
            <div class="auth-progress-step is-active">
              <strong>1</strong>
              <span>Pick a provider</span>
            </div>
            <div class="auth-progress-step ${authStatus.authenticated ? "is-active" : ""}">
              <strong>2</strong>
              <span>Authenticate</span>
            </div>
            <div class="auth-progress-step ${authStatus.authenticated ? "is-active" : ""}">
              <strong>3</strong>
              <span>Open workspace</span>
            </div>
          </div>

          <div class="auth-summary-card">
            <p class="panel-eyebrow">Current State</p>
            <h2>${authStatus.authenticated ? "Connected" : "Awaiting sign-in"}</h2>
            <p>${authStatus.authenticated ? `Active provider: ${escapeHtml(linkedProviderName)}` : "Choose a provider card on the right, then complete API-key or device-code onboarding."}</p>
            <div class="auth-summary-actions">
              <button type="button" class="auth-primary-button" data-role="open-workspace" ${authStatus.authenticated ? "" : "disabled"}>Open Workspace</button>
              <button type="button" class="auth-secondary-button" data-role="go-settings">Settings</button>
              <button type="button" class="auth-secondary-button" data-role="go-gateway">Gateway</button>
              <button type="button" class="auth-secondary-button" data-role="go-dashboard">Dashboard</button>
              <button type="button" class="auth-ghost-button" data-role="logout" ${authStatus.authenticated ? "" : "disabled"}>Logout</button>
            </div>
          </div>

          <div class="auth-side-notes">
            <div class="auth-note">
              <span>Env file</span>
              <strong>${escapeHtml(state.env?.env_path || authStatus.env_path || "~/.caspian/.env")}</strong>
            </div>
            <div class="auth-note">
              <span>Config provider</span>
              <strong>${escapeHtml(authStatus.config_provider || "auto")}</strong>
            </div>
            <div class="auth-note">
              <span>Live route</span>
              <strong>#/auth</strong>
            </div>
          </div>
        </section>

        <section class="auth-workbench">
          <header class="auth-workbench-header">
            <div>
              <p class="panel-eyebrow">Provider Grid</p>
              <h3>Select how KAIJU should talk to models</h3>
            </div>
            <div class="auth-banner ${state.error ? "is-error" : authStatus.authenticated ? "is-success" : ""}">
              ${escapeHtml(state.error || state.notice || (authStatus.authenticated ? `${linkedProviderName} ready for workspace` : "No credentials linked yet"))}
            </div>
          </header>

          <div class="auth-provider-grid">
            ${state.providers.length ? state.providers.map((providerItem) => `
              <button
                type="button"
                class="auth-provider-card ${providerItem.id === state.selectedId ? "is-selected" : ""}"
                data-provider-id="${escapeHtml(providerItem.id)}"
                aria-pressed="${providerItem.id === state.selectedId ? "true" : "false"}"
              >
                <div class="auth-provider-card-head">
                  <strong>${escapeHtml(providerItem.name)}</strong>
                  <span class="auth-provider-pill" data-state="${providerStatusClass(providerItem)}">${escapeHtml(providerFlowLabel(providerItem))}</span>
                </div>
                <p>${escapeHtml(providerItem.summary || "")}</p>
                <div class="auth-provider-meta">
                  <span>${providerItem.featured ? "Recommended" : "Available"}</span>
                  <span>${providerItem.status?.logged_in || providerItem.status?.configured ? "Linked" : providerItem.supports_web_login ? "Web flow" : "Manual"}</span>
                </div>
              </button>
            `).join("") : `
              <article class="auth-empty-card">
                <strong>No providers returned</strong>
                <p>Start the Kaiju services, then refresh this page so the auth API can return the provider catalog.</p>
                <button type="button" class="auth-secondary-button" data-role="refresh-auth">Refresh providers</button>
              </article>
            `}
          </div>

          <div class="auth-detail-grid">
            <section class="auth-detail-card" data-role="provider-setup-panel" tabindex="-1">
              <div class="auth-detail-head">
                <div>
                  <p class="panel-eyebrow">Selected Provider</p>
                  <h3>${escapeHtml(provider?.name || "No provider selected")}</h3>
                </div>
                ${provider?.docs_url ? `<a class="auth-link-button" href="${escapeHtml(provider.docs_url)}" target="_blank" rel="noreferrer">Docs</a>` : ""}
              </div>
              <p class="auth-detail-copy">${escapeHtml(provider?.summary || "Select a provider to continue.")}</p>

              ${canSaveKey ? `
                <form class="auth-form" data-role="api-key-form">
                  <label>
                    <span>API key</span>
                    <input name="api_key" type="password" autocomplete="off" spellcheck="false" required placeholder="Paste ${escapeHtml(provider.name)} key" />
                  </label>
                  <label>
                    <span>Base URL (optional)</span>
                    <input name="base_url" type="url" spellcheck="false" value="${escapeHtml(provider.base_url_default || "")}" placeholder="${escapeHtml(provider.base_url_default || "")}" />
                  </label>
                  ${provider.id === "openrouter" ? `
                    <label>
                      <span>Save key as</span>
                      <select name="env_key">
                        <option value="OPENROUTER_API_KEY">OPENROUTER_API_KEY</option>
                        <option value="OPENAI_API_KEY">OPENAI_API_KEY</option>
                      </select>
                    </label>
                  ` : ""}
                  <div class="auth-form-actions">
                    <button type="submit" class="auth-primary-button" ${state.busy ? "disabled" : ""}>Save API Key</button>
                    <button type="button" class="auth-secondary-button" data-role="refresh-auth">Refresh</button>
                  </div>
                </form>
              ` : ""}

              ${canStartDeviceCode ? `
                <div class="auth-device-block">
                  <div class="auth-device-header">
                    <div>
                      <span>Device-code login</span>
                      <strong>${sessionPending ? "Waiting for approval" : sessionTerminal ? `Status: ${escapeHtml(session.status)}` : "Start a browser sign-in handoff"}</strong>
                    </div>
                    <button type="button" class="auth-primary-button" data-role="start-device" ${state.busy || sessionPending ? "disabled" : ""}>Start OAuth</button>
                  </div>

                  ${session ? `
                    <div class="auth-device-grid">
                      <div class="auth-device-card">
                        <span>User code</span>
                        <strong>${escapeHtml(session.user_code || "pending")}</strong>
                        <a href="${escapeHtml(verificationUrl || "#")}" target="_blank" rel="noreferrer">${escapeHtml(verificationUrl || "Verification link pending")}</a>
                        <p>${sessionPending ? "Keep this page open while KAIJU polls for approval." : escapeHtml(session.error_message || "Flow finished.")}</p>
                      </div>
                      <div class="auth-qr-card">
                        ${qrUrl ? `<img src="${escapeHtml(qrUrl)}" alt="Device code verification QR" />` : `<div class="auth-qr-placeholder">QR pending</div>`}
                      </div>
                    </div>
                    <div class="auth-form-actions">
                      <button type="button" class="auth-secondary-button" data-role="refresh-auth">Refresh</button>
                      <button type="button" class="auth-ghost-button" data-role="cancel-session" ${sessionPending ? "" : "disabled"}>Cancel Session</button>
                    </div>
                  ` : `
                    <p class="auth-device-help">KAIJU will generate a user code, verification link, and QR handoff, then poll the provider until the sign-in completes.</p>
                  `}
                </div>
              ` : ""}

              ${!canSaveKey && !canStartDeviceCode ? `
                <div class="auth-manual-card">
                  <strong>Manual handoff required</strong>
                  <p>${escapeHtml(providerFlowLabel(provider))} is currently surfaced as a read-only status in Phase 9A. Use the linked docs or local CLI session, then return here and refresh.</p>
                  <div class="auth-form-actions">
                    <button type="button" class="auth-secondary-button" data-role="refresh-auth">Refresh</button>
                  </div>
                </div>
              ` : ""}

              ${renderModelPicker(provider)}
            </section>

            <section class="auth-detail-card">
              <div class="auth-detail-head">
                <div>
                  <p class="panel-eyebrow">Environment Snapshot</p>
                  <h3>Non-secret status</h3>
                </div>
              </div>
              <ul class="auth-env-list">
                ${envRows || `<li><span>No env keys for this provider</span><strong data-state="unset">n/a</strong></li>`}
              </ul>
              <p class="auth-detail-foot">Only presence and source are shown here. Actual key values never come back to the browser.</p>
            </section>
          </div>
        </section>
      </div>
    `;

    container.querySelectorAll("[data-provider-id]").forEach((button) => {
      button.addEventListener("click", () => {
        state.selectedId = button.dataset.providerId || state.selectedId;
        const nextProvider = selectedProvider();
        state.notice = nextProvider ? `${nextProvider.name} selected. Choose credentials and model below.` : "";
        state.error = "";
        render();
        scrollToProviderSetup(true);
        loadModelsForSelectedProvider(false, true).catch((error) => {
          state.model.error = error instanceof Error ? error.message : String(error);
          render();
          scrollToProviderSetup();
        });
      });
    });

    container.querySelectorAll("[data-role='refresh-auth']").forEach((button) => {
      button.addEventListener("click", () => {
        refresh().catch((error) => {
          state.error = error instanceof Error ? error.message : String(error);
          render();
        });
      });
    });
    container.querySelector("[data-role='open-workspace']")?.addEventListener("click", () => options.onAuthenticated?.(state.status));
    container.querySelectorAll("[data-role='go-settings']").forEach((button) => {
      button.addEventListener("click", () => options.onSettings?.());
    });
    container.querySelector("[data-role='go-gateway']")?.addEventListener("click", () => options.onGateway?.());
    container.querySelector("[data-role='go-dashboard']")?.addEventListener("click", () => options.onDashboard?.());
    container.querySelector("[data-role='logout']")?.addEventListener("click", async () => {
      if (!state.status?.active_provider) return;
      state.busy = true;
      state.notice = "";
      state.error = "";
      render();
      try {
        await logoutProvider(state.status.active_provider);
        state.notice = "Credentials cleared.";
        await refresh();
        options.onLogout?.();
      } catch (error) {
        state.error = error instanceof Error ? error.message : String(error);
      } finally {
        state.busy = false;
        render();
      }
    });

    container.querySelector("[data-role='api-key-form']")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const activeProvider = selectedProvider();
      const apiKey = String(form.get("api_key") || "").trim();
      if (!activeProvider) {
        state.error = "Select a provider before saving credentials.";
        render();
        return;
      }
      if (!apiKey) {
        state.error = `Paste a ${activeProvider.name} API key before saving.`;
        render();
        return;
      }
      state.busy = true;
      state.notice = "";
      state.error = "";
      render();
      try {
        await saveApiKey({
          provider_id: activeProvider.id,
          api_key: apiKey,
          base_url: String(form.get("base_url") || "").trim(),
          env_key: String(form.get("env_key") || "").trim(),
        });
        state.notice = `${activeProvider.name} linked successfully. Choose a model below, then use Open Workspace.`;
        await refresh();
        scrollToProviderSetup();
      } catch (error) {
        state.error = error instanceof Error ? error.message : String(error);
      } finally {
        state.busy = false;
        render();
      }
    });

    container.querySelector("[data-role='start-device']")?.addEventListener("click", async () => {
      const activeProvider = selectedProvider();
      if (!activeProvider) {
        state.error = "Select a provider before starting OAuth.";
        render();
        return;
      }
      state.busy = true;
      state.notice = "";
      state.error = "";
      render();
      try {
        state.session = await startLogin({ provider_id: activeProvider.id, flow: "device_code" });
        state.notice = `${activeProvider.name} device-code flow started.`;
        render();
        startPolling(state.session.session_id);
      } catch (error) {
        state.error = error instanceof Error ? error.message : String(error);
        state.busy = false;
        render();
      }
    });

    container.querySelector("[data-role='cancel-session']")?.addEventListener("click", async () => {
      if (!session?.session_id) return;
      await cancelAuthSession(session.session_id);
      clearTimers();
      state.session = null;
      state.notice = "OAuth session cancelled.";
      render();
    });

    container.querySelector("[data-role='auth-model-select']")?.addEventListener("change", (event) => {
      state.model.selected = event.currentTarget.value;
    });
    container.querySelector("[data-role='reload-provider-models']")?.addEventListener("click", () => {
      loadModelsForSelectedProvider(true).catch((error) => {
        state.model.error = error instanceof Error ? error.message : String(error);
        render();
      });
    });
    container.querySelector("[data-role='save-provider-model']")?.addEventListener("click", async () => {
      const activeProvider = selectedProvider();
      const modelField = container.querySelector("[data-role='auth-model-select']");
      const model = String(modelField?.value || state.model.selected || "").trim();
      if (!activeProvider || !model) {
        state.model.error = "Select a provider model before saving.";
        render();
        return;
      }
      state.busy = true;
      state.model.error = "";
      state.notice = "";
      render();
      try {
        const payload = await switchModel({ provider: activeProvider.id, model });
        state.model.current = payload.current ?? { provider: activeProvider.id, model };
        state.model.selected = model;
        state.notice = `${activeProvider.name} model set to ${model}.`;
        await loadModelsForSelectedProvider();
      } catch (error) {
        state.model.error = error instanceof Error ? error.message : String(error);
      } finally {
        state.busy = false;
        render();
      }
    });
  }

  function startPolling(sessionId) {
    window.clearInterval(state.pollTimer);
    state.pollTimer = window.setInterval(async () => {
      try {
        const session = await fetchAuthSession(sessionId);
        state.session = session;
        state.busy = session.status === "pending";
        render();
        if (session.status === "approved") {
          clearTimers();
          state.notice = `${selectedProvider()?.name || "Provider"} approved. Opening workspace...`;
          await refresh();
          scheduleWorkspaceOpen();
        }
        if (session.status === "error" || session.status === "expired") {
          clearTimers();
          state.busy = false;
          state.error = session.error_message || `Session ${session.status}.`;
          render();
        }
      } catch (error) {
        clearTimers();
        state.busy = false;
        state.error = error instanceof Error ? error.message : String(error);
        render();
      }
    }, 2500);
  }

  async function refresh() {
    if (disposed) return;
    state.error = "";
    const [status, providerPayload, envPayload] = await Promise.all([
      fetchAuthStatus(),
      fetchAuthProviders(),
      fetchAuthEnv(),
    ]);
    if (disposed) return;
    state.status = status;
    state.providers = Array.isArray(providerPayload.providers) ? providerPayload.providers : [];
    state.env = envPayload;
    if (!state.providers.some((provider) => provider.id === state.selectedId)) {
      state.selectedId = status.active_provider || "openrouter";
    }
    if (!state.providers.some((provider) => provider.id === state.selectedId) && state.providers.length > 0) {
      state.selectedId = state.providers[0].id;
    }
    render();
    await loadModelsForSelectedProvider();
  }

  async function loadModelsForSelectedProvider(force = false, scrollAfter = false) {
    if (disposed) return;
    const providerId = state.selectedId;
    if (!providerId) return;
    if (!force && state.model.providerId === providerId && state.model.models.length) {
      if (scrollAfter) scrollToProviderSetup();
      return;
    }
    const token = ++state.model.requestToken;
    state.model = {
      ...state.model,
      providerId,
      loading: true,
      error: "",
    };
    render();
    if (scrollAfter) scrollToProviderSetup();
    try {
      const payload = await fetchAvailableModels(providerId, "");
      if (disposed || token !== state.model.requestToken) return;
      const models = Array.isArray(payload.available_models) ? payload.available_models : [];
      const current = payload.current ?? state.model.current;
      const currentModel = current?.provider === providerId ? current?.model : "";
      state.model = {
        ...state.model,
        providerId,
        current,
        models,
        selected: currentModel && models.includes(currentModel) ? currentModel : models[0] || "",
        loading: false,
        error: "",
      };
      render();
      if (scrollAfter) scrollToProviderSetup();
    } catch (error) {
      if (disposed || token !== state.model.requestToken) return;
      state.model = {
        ...state.model,
        providerId,
        loading: false,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
      if (scrollAfter) scrollToProviderSetup();
    }
  }

  refresh().catch((error) => {
    if (disposed) return;
    state.error = error instanceof Error ? error.message : String(error);
    render();
  });

  return {
    destroy() {
      disposed = true;
      clearTimers();
    },
  };
}
