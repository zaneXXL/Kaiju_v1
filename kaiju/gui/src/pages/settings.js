import { fetchAuthStatus } from "../services/auth-client.js";
import { fetchConfig, fetchConfigSchema, patchConfig, resetConfig } from "../services/config-client.js";
import {
  fetchAuxiliaryModels,
  fetchAvailableModels,
  fetchCurrentModel,
  patchAuxiliaryModels,
  switchModel,
} from "../services/model-client.js";
import { createAdvancedPanel } from "../panels/settings/advanced.js";
import { browserPanel } from "../panels/settings/browser.js";
import { checkpointsPanel } from "../panels/settings/checkpoints.js";
import { displayPanel } from "../panels/settings/display.js";
import { generalPanel } from "../panels/settings/general.js";
import { platformsPanel } from "../panels/settings/platforms.js";
import { providersPanel } from "../panels/settings/providers.js";
import { terminalPanel } from "../panels/settings/terminal.js";
import { toolsPanel } from "../panels/settings/tools.js";
import { voicePanel } from "../panels/settings/voice.js";
import { memoryPanel } from "../panels/settings/memory.js";
import { manufacturingPanel } from "../panels/settings/manufacturing.js";
import {
  accountProfilePanel,
  aiConfigurationPanel,
  aiTrainingPanel,
  appearancePanel,
  automationPanel,
  dangerZonePanel,
  developerPanel,
  exportDefaultsPanel,
  knowledgeMemoryPanel,
  materialDatabasePanel,
  sessionManagementPanel,
  simulationSettingsPanel,
  standardsCompliancePanel,
} from "../panels/settings/phase4-sections.js";
import { pluginsPanel } from "./plugins.js";
import { skillsPanel } from "./skills.js";
import { escapeHtml, topLevelSectionKeys } from "../panels/settings/shared.js";
import { fetchToolCategories, fetchToolStatus, patchToolConfig, saveToolEnv } from "../services/tools-client.js";
import { deletePlugin, fetchPluginsList, installPlugin, togglePlugin, updatePlugin } from "../services/plugins-client.js";
import { fetchInstalledSkills, fetchSkillsHub, installSkill, toggleSkill, uninstallSkill } from "../services/skills-client.js";
import {
  fetchGatewayPlatforms,
  fetchGatewaySessions,
  fetchGatewayStatus,
  patchGatewayPlatform,
  startGateway,
  stopGateway,
} from "../services/gateway-client.js";

const CURATED_PANELS = [
  accountProfilePanel,
  appearancePanel,
  aiConfigurationPanel,
  providersPanel,
  simulationSettingsPanel,
  knowledgeMemoryPanel,
  automationPanel,
  sessionManagementPanel,
  aiTrainingPanel,
  exportDefaultsPanel,
  materialDatabasePanel,
  standardsCompliancePanel,
  developerPanel,
  toolsPanel,
  platformsPanel,
  skillsPanel,
  pluginsPanel,
  terminalPanel,
  displayPanel,
  browserPanel,
  checkpointsPanel,
  voicePanel,
  memoryPanel,
  manufacturingPanel,
  generalPanel,
  dangerZonePanel,
];
const COVERED_KEYS = CURATED_PANELS.flatMap((panel) => panel.sectionKeys);
const PANEL_DEFS = [...CURATED_PANELS, createAdvancedPanel(COVERED_KEYS)];
const PANEL_IDS = new Set(PANEL_DEFS.map((panel) => panel.id));

function timeLabel(timestamp) {
  if (!timestamp) return "Not saved in this session";
  try {
    return new Date(timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return "Saved";
  }
}

function parseFieldValue(element) {
  const kind = element.dataset.fieldKind || "string";
  if (kind === "boolean") {
    return !!element.checked;
  }

  const raw = String(element.value ?? "").trim();
  if (kind === "integer") {
    if (!raw) return 0;
    const parsed = Number.parseInt(raw, 10);
    if (Number.isNaN(parsed)) {
      throw new Error("Expected an integer value.");
    }
    return parsed;
  }

  if (kind === "number") {
    if (!raw) return 0;
    const parsed = Number.parseFloat(raw);
    if (Number.isNaN(parsed)) {
      throw new Error("Expected a numeric value.");
    }
    return parsed;
  }

  if (kind === "array") {
    return raw ? JSON.parse(raw) : [];
  }

  if (kind === "object") {
    return raw ? JSON.parse(raw) : {};
  }

  if (kind === "json") {
    return raw ? JSON.parse(raw) : null;
  }

  return raw;
}

function saveToneClass(saveState) {
  if (saveState === "saving") return "is-saving";
  if (saveState === "saved") return "is-saved";
  if (saveState === "error") return "is-error";
  return "";
}

function issueToneClass(severity) {
  if (severity === "error") return "is-error";
  if (severity === "warning") return "is-warning";
  return "is-info";
}

export function renderSettingsPage(container, options = {}) {
  let disposed = false;
  const requestedPanelId = new URLSearchParams(window.location.search).get("settingsPanel") || "";
  const state = {
    authStatus: options.authStatus ?? null,
    schema: null,
    config: null,
    raw: null,
    configPath: "",
    schemaVersion: "",
    issues: [],
    loading: true,
    panelId: PANEL_IDS.has(requestedPanelId) ? requestedPanelId : "account-profile",
    saveState: "idle",
    saveMessage: "Waiting for config snapshot...",
    lastSavedAt: 0,
    error: "",
    requestToken: 0,
    modelRequestToken: 0,
    modelState: {
      current: null,
      providers: [],
      selectedProvider: "",
      allAvailableModels: [],
      auxiliaryTasks: [],
      auxiliaryProviders: [],
      auxiliaryDrafts: {},
      providerModelMap: {},
      search: "",
      error: "",
    },
    toolState: {
      toolsets: [],
      categoryMap: {},
      activeToolId: "",
      providerDrafts: {},
      envDrafts: {},
      mcpDrafts: [],
      envPath: "",
      configPath: "",
      error: "",
    },
    skillsState: {
      installed: [],
      counts: {},
      skillsDir: "",
      hubItems: [],
      sourceCounts: {},
      timedOut: [],
      total: 0,
      totalPages: 1,
      page: 1,
      pageSize: 24,
      query: "",
      sourceFilter: "all",
      loadingHub: false,
      hubLoaded: false,
      error: "",
      hubError: "",
    },
    pluginsState: {
      plugins: [],
      counts: {},
      pluginsDir: "",
      installIdentifier: "",
      installEnable: true,
      error: "",
    },
    gatewayState: {
      status: null,
      counts: {},
      platforms: [],
      sessions: [],
      drafts: {},
      configPath: "",
      envPath: "",
      error: "",
      loading: false,
    },
  };

  function currentPanel() {
    return PANEL_DEFS.find((panel) => panel.id === state.panelId) ?? PANEL_DEFS[0];
  }

  function updateSaveStatus(nextState, message = "") {
    if (disposed) return;
    state.saveState = nextState;
    state.saveMessage = message || (
      nextState === "saving"
        ? "Saving to ~/.caspian/config.yaml..."
        : nextState === "saved"
          ? `Saved at ${timeLabel(state.lastSavedAt)}`
          : nextState === "error"
            ? "Could not save config."
            : "Ready"
    );
    const badge = container.querySelector("[data-role='save-badge']");
    if (badge) {
      badge.className = `settings-save-badge ${saveToneClass(state.saveState)}`;
      badge.textContent = state.saveMessage;
    }
  }

  function applyModelPayloads(currentPayload, availablePayload, auxiliaryPayload) {
    const providers = availablePayload?.providers ?? currentPayload?.providers ?? [];
    const providerModelMap = {};
    for (const provider of providers) {
      providerModelMap[provider.id] = Array.isArray(provider.models) ? [...provider.models] : [];
    }
    const auxiliaryProviders = auxiliaryPayload?.providers ?? [];
    for (const provider of auxiliaryProviders) {
      if (!(provider.id in providerModelMap)) {
        providerModelMap[provider.id] = Array.isArray(provider.models) ? [...provider.models] : [];
      }
    }

    const selectedProvider = availablePayload?.selected_provider
      || state.modelState.selectedProvider
      || currentPayload?.current?.provider
      || providers.find((provider) => provider.available_for_selection)?.id
      || providers[0]?.id
      || "";
    const auxiliaryTasks = auxiliaryPayload?.tasks ?? [];
    const auxiliaryDrafts = Object.fromEntries(
      auxiliaryTasks.map((task) => [
        task.task,
        {
          provider: task.provider || "auto",
          model: task.model || "",
          base_url: task.base_url || "",
        },
      ])
    );

    state.modelState = {
      ...state.modelState,
      current: currentPayload?.current ?? availablePayload?.current ?? null,
      providers,
      selectedProvider,
      allAvailableModels: availablePayload?.available_models ?? providerModelMap[selectedProvider] ?? [],
      auxiliaryTasks,
      auxiliaryProviders,
      auxiliaryDrafts,
      providerModelMap,
      error: "",
    };
  }

  function applyToolPayloads(statusPayload, categoriesPayload) {
    const categories = categoriesPayload?.categories ?? statusPayload?.categories ?? [];
    const toolsets = statusPayload?.toolsets ?? [];
    const categoryMap = Object.fromEntries(categories.map((tool) => [tool.id, tool]));
    const activeToolId = state.toolState.activeToolId && categoryMap[state.toolState.activeToolId]
      ? state.toolState.activeToolId
      : "";
    const providerDrafts = Object.fromEntries(
      categories.map((tool) => [
        tool.id,
        tool.active_provider_id || tool.providers?.[0]?.id || "",
      ])
    );
    const envDrafts = Object.fromEntries(categories.map((tool) => [tool.id, {}]));
    const mcpServers = statusPayload?.mcp_servers ?? categoriesPayload?.mcp_servers ?? [];
    const mcpDrafts = mcpServers.map((server) => ({
      ...server,
      argsText: (server.args ?? []).join(", "),
      includeText: (server.tools_include ?? []).join(", "),
      excludeText: (server.tools_exclude ?? []).join(", "),
    }));

    state.toolState = {
      ...state.toolState,
      toolsets,
      categoryMap,
      activeToolId,
      providerDrafts,
      envDrafts,
      mcpDrafts,
      envPath: statusPayload?.env_path || categoriesPayload?.env_path || "",
      configPath: statusPayload?.config_path || categoriesPayload?.config_path || "",
      error: "",
    };
  }

  function applySkillsInstalledPayload(payload) {
    state.skillsState = {
      ...state.skillsState,
      installed: payload?.skills ?? [],
      counts: payload?.counts ?? {},
      skillsDir: payload?.skills_dir || state.skillsState.skillsDir,
      error: "",
    };
  }

  function applySkillsHubPayload(payload) {
    state.skillsState = {
      ...state.skillsState,
      hubItems: payload?.items ?? [],
      sourceCounts: payload?.source_counts ?? {},
      timedOut: payload?.timed_out ?? [],
      total: payload?.total ?? 0,
      totalPages: payload?.total_pages ?? 1,
      page: payload?.page ?? 1,
      pageSize: payload?.page_size ?? state.skillsState.pageSize,
      query: payload?.query ?? state.skillsState.query,
      sourceFilter: payload?.source_filter ?? state.skillsState.sourceFilter,
      loadingHub: false,
      hubLoaded: true,
      hubError: "",
    };
  }

  function applyPluginsPayload(payload) {
    state.pluginsState = {
      ...state.pluginsState,
      plugins: payload?.plugins ?? [],
      counts: payload?.counts ?? {},
      pluginsDir: payload?.plugins_dir || state.pluginsState.pluginsDir,
      error: "",
    };
  }

  function buildGatewayDraft(platform) {
    const textValues = platform?.text_values ?? {};
    const textEnvKeys = platform?.text_env_keys ?? {};
    const secrets = {};
    for (const envKey of Object.keys(platform?.secret_states ?? {})) {
      secrets[envKey] = "";
    }
    return {
      enabled: !!platform?.enabled,
      reply_to_mode: platform?.reply_to_mode || "first",
      gateway_restart_notification: platform?.gateway_restart_notification !== false,
      sectionKey: platform?.section_key || "",
      section: { ...(platform?.section ?? {}) },
      extra: { ...(platform?.extra ?? {}) },
      textValues: {
        home_channel: textValues.home_channel || platform?.home_channel?.chat_id || "",
        home_channel_name: textValues.home_channel_name || platform?.home_channel?.name || "",
        home_channel_thread_id: textValues.home_channel_thread_id || platform?.home_channel?.thread_id || "",
        host_env: textValues.host_env || platform?.extra?.host || "",
        port_env: textValues.port_env || String(platform?.extra?.port ?? ""),
        cors_env: textValues.cors_env || platform?.extra?.cors_origins?.join?.(", ") || "",
        model_env: textValues.model_env || platform?.extra?.model_name || "",
        enabled_env: textValues.enabled_env || "",
      },
      textEnvKeys,
      secrets,
    };
  }

  function applyGatewayPayloads(statusPayload, platformsPayload, sessionsPayload) {
    const platforms = platformsPayload?.platforms ?? [];
    const drafts = { ...state.gatewayState.drafts };
    for (const platform of platforms) {
      const existing = drafts[platform.id];
      const baseDraft = buildGatewayDraft(platform);
      drafts[platform.id] = existing ? { ...baseDraft, ...existing, textValues: { ...baseDraft.textValues, ...(existing.textValues ?? {}) }, section: { ...baseDraft.section, ...(existing.section ?? {}) }, extra: { ...baseDraft.extra, ...(existing.extra ?? {}) }, secrets: { ...baseDraft.secrets, ...(existing.secrets ?? {}) } } : baseDraft;
    }
    state.gatewayState = {
      ...state.gatewayState,
      status: statusPayload ?? state.gatewayState.status,
      counts: platformsPayload?.counts ?? state.gatewayState.counts,
      platforms,
      sessions: sessionsPayload?.sessions ?? state.gatewayState.sessions,
      drafts,
      configPath: platformsPayload?.config_path || statusPayload?.config_path || state.gatewayState.configPath,
      envPath: platformsPayload?.env_path || statusPayload?.env_path || state.gatewayState.envPath,
      error: "",
      loading: false,
    };
  }

  async function refresh() {
    if (disposed) return;
    state.loading = true;
    state.error = "";
    render();
    try {
      const [
        configPayload,
        schemaPayload,
        authStatus,
        currentModelPayload,
        availableModelsPayload,
        auxiliaryPayload,
      toolStatusPayload,
      toolCategoriesPayload,
      installedSkillsPayload,
      pluginsPayload,
      gatewayStatusPayload,
      gatewayPlatformsPayload,
      gatewaySessionsPayload,
    ] = await Promise.all([
      fetchConfig(),
      fetchConfigSchema(),
      state.authStatus ? Promise.resolve(state.authStatus) : fetchAuthStatus().catch(() => ({ authenticated: false })),
      fetchCurrentModel(),
        fetchAvailableModels(state.modelState.selectedProvider),
        fetchAuxiliaryModels(),
      fetchToolStatus(),
      fetchToolCategories(),
      fetchInstalledSkills(),
      fetchPluginsList(),
      fetchGatewayStatus().catch((error) => ({ ok: false, error: error instanceof Error ? error.message : String(error) })),
      fetchGatewayPlatforms().catch((error) => ({ ok: false, error: error instanceof Error ? error.message : String(error) })),
      fetchGatewaySessions(25).catch((error) => ({ ok: false, error: error instanceof Error ? error.message : String(error) })),
    ]);
      if (disposed) return;
      state.authStatus = authStatus;
      state.schema = schemaPayload.schema;
      state.config = configPayload.config;
      state.raw = configPayload.raw;
      state.configPath = configPayload.config_path || schemaPayload.config_path || "~/.caspian/config.yaml";
      state.schemaVersion = String(configPayload.schema_version ?? schemaPayload.schema_version ?? "");
      state.issues = configPayload.issues ?? [];
      applyModelPayloads(currentModelPayload, availableModelsPayload, auxiliaryPayload);
      applyToolPayloads(toolStatusPayload, toolCategoriesPayload);
      applySkillsInstalledPayload(installedSkillsPayload);
      applyPluginsPayload(pluginsPayload);
      applyGatewayPayloads(
        gatewayStatusPayload?.ok === false ? null : gatewayStatusPayload,
        gatewayPlatformsPayload?.ok === false ? null : gatewayPlatformsPayload,
        gatewaySessionsPayload?.ok === false ? null : gatewaySessionsPayload,
      );
      const gatewayErrors = [
        gatewayStatusPayload?.ok === false ? gatewayStatusPayload.error : "",
        gatewayPlatformsPayload?.ok === false ? gatewayPlatformsPayload.error : "",
        gatewaySessionsPayload?.ok === false ? gatewaySessionsPayload.error : "",
      ].filter(Boolean);
      if (gatewayErrors.length) {
        state.gatewayState = {
          ...state.gatewayState,
          error: gatewayErrors.join(" | "),
        };
      }
      state.loading = false;
      updateSaveStatus("idle", "Settings loaded from disk.");
      render();
    } catch (error) {
      if (disposed) return;
      state.loading = false;
      state.error = error instanceof Error ? error.message : String(error);
      updateSaveStatus("error", state.error);
      render();
    }
  }

  async function reloadAvailableModels(providerId = state.modelState.selectedProvider, search = state.modelState.search) {
    if (disposed) return;
    const token = ++state.modelRequestToken;
    try {
      const payload = await fetchAvailableModels(providerId, search);
      if (disposed || token !== state.modelRequestToken) return;
      const providers = payload?.providers ?? state.modelState.providers;
      const providerModelMap = { ...(state.modelState.providerModelMap ?? {}) };
      for (const provider of providers) {
        providerModelMap[provider.id] = Array.isArray(provider.models) ? [...provider.models] : [];
      }
      state.modelState = {
        ...state.modelState,
        current: payload?.current ?? state.modelState.current,
        providers,
        selectedProvider: payload?.selected_provider || providerId || state.modelState.selectedProvider,
        allAvailableModels: payload?.available_models ?? [],
        providerModelMap,
        search: payload?.query ?? search ?? "",
        error: "",
      };
      render();
    } catch (error) {
      if (disposed) return;
      state.modelState = {
        ...state.modelState,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  async function persistConfigPatch(payload) {
    const token = ++state.requestToken;
    updateSaveStatus("saving");
    try {
      const response = await patchConfig(payload);
      if (token !== state.requestToken) return;
      state.config = response.config;
      state.raw = response.raw;
      state.issues = response.issues ?? [];
      state.configPath = response.config_path || state.configPath;
      state.schemaVersion = String(response.schema_version ?? state.schemaVersion);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `Saved to ${state.configPath}`);
      render();
    } catch (error) {
      if (token !== state.requestToken) return;
      const message = error instanceof Error ? error.message : String(error);
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistModelSwitch(payload) {
    updateSaveStatus("saving", "Switching active model...");
    try {
      await switchModel(payload);
      await refresh();
      updateSaveStatus("saved", "Main model switched.");
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistAuxiliaryPatch(payload, successMessage) {
    updateSaveStatus("saving", successMessage.startsWith("Reset") ? "Resetting auxiliary tasks..." : "Saving auxiliary model routing...");
    try {
      const response = await patchAuxiliaryModels(payload);
      state.modelState = {
        ...state.modelState,
        auxiliaryTasks: response.tasks ?? [],
        auxiliaryProviders: response.providers ?? state.modelState.auxiliaryProviders,
        auxiliaryDrafts: Object.fromEntries(
          (response.tasks ?? []).map((task) => [
            task.task,
            {
              provider: task.provider || "auto",
              model: task.model || "",
              base_url: task.base_url || "",
            },
          ])
        ),
      };
      await refresh();
      updateSaveStatus("saved", successMessage);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistToolConfig(payload, successMessage = "Tool configuration saved.") {
    updateSaveStatus("saving", "Saving tool configuration...");
    try {
      const response = await patchToolConfig(payload);
      applyToolPayloads(response, response);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", successMessage);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.toolState.error = message;
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistToolEnv(toolId) {
    const envValues = state.toolState.envDrafts?.[toolId] ?? {};
    const filteredValues = Object.fromEntries(
      Object.entries(envValues).filter(([, value]) => String(value ?? "").trim())
    );
    if (!Object.keys(filteredValues).length) {
      updateSaveStatus("error", "Add at least one environment value before saving.");
      render();
      return;
    }

    updateSaveStatus("saving", "Saving tool environment values...");
    try {
      const response = await saveToolEnv({ values: filteredValues });
      applyToolPayloads(response, response);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `${toolId} environment updated.`);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.toolState.error = message;
      updateSaveStatus("error", message);
      render();
    }
  }

  async function loadSkillsHub(query = state.skillsState.query, source = state.skillsState.sourceFilter, page = 1) {
    state.skillsState = {
      ...state.skillsState,
      loadingHub: true,
      hubError: "",
      query: query ?? "",
      sourceFilter: source ?? "all",
      page,
    };
    render();
    try {
      const payload = await fetchSkillsHub(query, source, page, state.skillsState.pageSize);
      applySkillsHubPayload(payload);
      render();
    } catch (error) {
      state.skillsState = {
        ...state.skillsState,
        loadingHub: false,
        hubLoaded: true,
        hubError: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  async function refreshInstalledSkills() {
    try {
      applySkillsInstalledPayload(await fetchInstalledSkills());
      render();
    } catch (error) {
      state.skillsState = {
        ...state.skillsState,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  async function persistSkillInstall(identifier, force = false) {
    updateSaveStatus("saving", "Installing skill from the hub...");
    try {
      const payload = await installSkill({ identifier, force });
      applySkillsInstalledPayload(payload);
      if (payload?.updated) {
        await loadSkillsHub(state.skillsState.query, state.skillsState.sourceFilter, state.skillsState.page);
      } else {
        render();
      }
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `Installed ${payload?.updated || identifier}.`);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.skillsState = { ...state.skillsState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistSkillUninstall(name) {
    updateSaveStatus("saving", "Removing skill from ~/.caspian/skills...");
    try {
      const payload = await uninstallSkill(name);
      applySkillsInstalledPayload(payload);
      if (state.skillsState.hubLoaded) {
        await loadSkillsHub(state.skillsState.query, state.skillsState.sourceFilter, state.skillsState.page);
      } else {
        render();
      }
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `Uninstalled ${name}.`);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.skillsState = { ...state.skillsState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistSkillToggle(name, enabled) {
    updateSaveStatus("saving", `${enabled ? "Enabling" : "Disabling"} skill...`);
    try {
      const payload = await toggleSkill({ name, enabled });
      applySkillsInstalledPayload(payload);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `${enabled ? "Enabled" : "Disabled"} ${name}.`);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.skillsState = { ...state.skillsState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function refreshPlugins() {
    try {
      applyPluginsPayload(await fetchPluginsList());
      render();
    } catch (error) {
      state.pluginsState = {
        ...state.pluginsState,
        error: error instanceof Error ? error.message : String(error),
      };
      render();
    }
  }

  async function persistPluginToggle(name, enabled) {
    updateSaveStatus("saving", `${enabled ? "Enabling" : "Disabling"} plugin...`);
    try {
      const payload = await togglePlugin({ name, enabled });
      applyPluginsPayload(payload);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `${enabled ? "Enabled" : "Disabled"} ${name}.`);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.pluginsState = { ...state.pluginsState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistPluginInstall() {
    const identifier = String(state.pluginsState.installIdentifier || "").trim();
    if (!identifier) {
      updateSaveStatus("error", "Enter a plugin repository before installing.");
      render();
      return;
    }
    updateSaveStatus("saving", "Installing plugin checkout...");
    try {
      const payload = await installPlugin({
        identifier,
        enable: state.pluginsState.installEnable !== false,
        force: false,
      });
      applyPluginsPayload(payload);
      state.pluginsState.installIdentifier = "";
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `Installed ${payload?.updated || identifier}.`);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.pluginsState = { ...state.pluginsState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistPluginUpdate(name) {
    updateSaveStatus("saving", `Updating ${name}...`);
    try {
      const payload = await updatePlugin({ name });
      applyPluginsPayload(payload);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `Updated ${name}.`);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.pluginsState = { ...state.pluginsState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function persistPluginDelete(name) {
    updateSaveStatus("saving", `Removing ${name}...`);
    try {
      const payload = await deletePlugin(name);
      applyPluginsPayload(payload);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `Removed ${name}.`);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.pluginsState = { ...state.pluginsState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function refreshGatewayState() {
    try {
      const [statusPayload, platformsPayload, sessionsPayload] = await Promise.all([
        fetchGatewayStatus(),
        fetchGatewayPlatforms(),
        fetchGatewaySessions(25),
      ]);
      applyGatewayPayloads(statusPayload, platformsPayload, sessionsPayload);
      render();
    } catch (error) {
      state.gatewayState = {
        ...state.gatewayState,
        error: error instanceof Error ? error.message : String(error),
        loading: false,
      };
      render();
    }
  }

  function updateGatewayDraft(platformId, updater) {
    const id = String(platformId || "").trim();
    if (!id) return;
    const current = state.gatewayState.drafts[id] ?? buildGatewayDraft(state.gatewayState.platforms.find((platform) => platform.id === id));
    const next = typeof updater === "function" ? updater(current) : updater;
    state.gatewayState.drafts[id] = {
      ...current,
      ...next,
      section: { ...(current.section ?? {}), ...(next?.section ?? {}) },
      extra: { ...(current.extra ?? {}), ...(next?.extra ?? {}) },
      textValues: { ...(current.textValues ?? {}), ...(next?.textValues ?? {}) },
      secrets: { ...(current.secrets ?? {}), ...(next?.secrets ?? {}) },
    };
    render();
  }

  async function persistGatewayPlatform(platformId) {
    const platform = state.gatewayState.platforms.find((item) => item.id === platformId);
    if (!platform) {
      updateSaveStatus("error", `Unknown gateway platform: ${platformId}`);
      return;
    }
    const draft = state.gatewayState.drafts[platformId] ?? buildGatewayDraft(platform);
    const env = {};
    const secrets = {};
    const textEnvKeys = platform.text_env_keys ?? {};

    for (const [logicalKey, envKey] of Object.entries(textEnvKeys)) {
      const value = String(draft.textValues?.[logicalKey] ?? "").trim();
      if (envKey && value) {
        env[envKey] = value;
      }
    }
    for (const [envKey, value] of Object.entries(draft.secrets ?? {})) {
      const text = String(value ?? "").trim();
      if (text) {
        secrets[envKey] = text;
      }
    }

    const payload = {
      platform: platform.id,
      enabled: !!draft.enabled,
      reply_to_mode: String(draft.reply_to_mode || "first"),
      gateway_restart_notification: !!draft.gateway_restart_notification,
      section_key: platform.section_key || "",
      section: { ...(draft.section ?? {}) },
      extra: { ...(draft.extra ?? {}) },
      env,
      secrets,
    };

    updateSaveStatus("saving", `Saving ${platform.label || platform.id}...`);
    try {
      const response = await patchGatewayPlatform(payload);
      applyGatewayPayloads(response, response, { sessions: state.gatewayState.sessions });
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", `${platform.label || platform.id} saved.`);
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.gatewayState = { ...state.gatewayState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function startGatewayRuntime() {
    updateSaveStatus("saving", "Starting gateway...");
    try {
      await startGateway();
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", "Gateway started.");
      await refreshGatewayState();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.gatewayState = { ...state.gatewayState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  async function stopGatewayRuntime() {
    updateSaveStatus("saving", "Stopping gateway...");
    try {
      await stopGateway();
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", "Gateway stopped.");
      await refreshGatewayState();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      state.gatewayState = { ...state.gatewayState, error: message };
      updateSaveStatus("error", message);
      render();
    }
  }

  function handleFieldMutation(element) {
    const path = element.dataset.configPath || "";
    if (!path) return;
    try {
      const value = parseFieldValue(element);
      persistConfigPatch({ path, value });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      updateSaveStatus("error", `${path}: ${message}`);
    }
  }

  async function handleReset() {
    if (!window.confirm("Reset the Caspian config back to DEFAULT_CONFIG values?")) {
      return;
    }
    updateSaveStatus("saving", "Resetting config to defaults...");
    try {
      const response = await resetConfig();
      state.config = response.config;
      state.raw = response.raw;
      state.issues = response.issues ?? [];
      state.configPath = response.config_path || state.configPath;
      state.schemaVersion = String(response.schema_version ?? state.schemaVersion);
      state.lastSavedAt = Date.now();
      updateSaveStatus("saved", "Defaults restored.");
      render();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      updateSaveStatus("error", message);
      render();
    }
  }

  function setSelectedModelProvider(providerId) {
    const nextId = String(providerId || "").trim();
    if (!nextId) return;
    state.modelState.selectedProvider = nextId;
    state.modelState.search = "";
    state.modelState.allAvailableModels = [...(state.modelState.providerModelMap[nextId] ?? [])];
    render();
    reloadAvailableModels(nextId, "");
  }

  function setModelSearch(value) {
    const nextSearch = String(value ?? "");
    state.modelState.search = nextSearch;
    render();
    reloadAvailableModels(state.modelState.selectedProvider, nextSearch);
  }

  function updateAuxiliaryDraft(task, field, value) {
    const current = state.modelState.auxiliaryDrafts[task] ?? { provider: "auto", model: "", base_url: "" };
    state.modelState.auxiliaryDrafts[task] = {
      ...current,
      [field]: value,
    };
  }

  function openToolDetail(toolId) {
    state.toolState.activeToolId = String(toolId || "");
    render();
  }

  function closeToolDetail() {
    state.toolState.activeToolId = "";
    render();
  }

  function selectToolProvider(toolId, providerId) {
    state.toolState.providerDrafts[toolId] = String(providerId || "");
    render();
  }

  function updateToolEnvDraft(toolId, envKey, value) {
    const current = state.toolState.envDrafts[toolId] ?? {};
    state.toolState.envDrafts[toolId] = {
      ...current,
      [envKey]: value,
    };
  }

  function updateMcpDraft(index, field, value) {
    const nextDrafts = [...(state.toolState.mcpDrafts ?? [])];
    nextDrafts[index] = {
      ...(nextDrafts[index] ?? {}),
      [field]: value,
    };
    state.toolState.mcpDrafts = nextDrafts;
  }

  function addMcpDraft() {
    state.toolState.mcpDrafts = [
      ...(state.toolState.mcpDrafts ?? []),
      {
        name: "",
        enabled: true,
        transport: "http",
        url: "",
        command: "",
        argsText: "",
        includeText: "",
        excludeText: "",
      },
    ];
    render();
  }

  function removeMcpDraft(index) {
    state.toolState.mcpDrafts = (state.toolState.mcpDrafts ?? []).filter((_, itemIndex) => itemIndex !== index);
    render();
  }

  async function persistMcpDrafts() {
    const payload = (state.toolState.mcpDrafts ?? []).map((server) => ({
      name: String(server.name || "").trim(),
      enabled: server.enabled === false || server.enabled === "false" ? false : true,
      transport: String(server.transport || "http"),
      url: String(server.url || "").trim(),
      command: String(server.command || "").trim(),
      args: String(server.argsText || "")
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
      tools_include: String(server.includeText || "")
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
      tools_exclude: String(server.excludeText || "")
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
    }));

    await persistToolConfig({ mcp_servers: payload }, "MCP server list saved.");
  }

  function render() {
    if (disposed) return;
    const authLinked = !!state.authStatus?.authenticated;
    const providerName = state.authStatus?.active_provider_name || state.authStatus?.active_provider || "No provider linked";
    const current = currentPanel();
    const sectionKeys = topLevelSectionKeys(state.schema);
    const advancedCoverage = sectionKeys.filter((key) => !COVERED_KEYS.includes(key)).length;
    const coverageCount = sectionKeys.length;
    const issueCount = state.issues.length;

    if (state.loading) {
      container.innerHTML = `
        <div class="settings-shell">
          <aside class="settings-sidebar">
            <div class="settings-sidebar-card">
              <p class="panel-eyebrow">Production Settings</p>
              <h1>KAIJU Settings</h1>
              <p>Loading production configuration, background systems, and solver defaults from the Caspian runtime...</p>
            </div>
          </aside>
          <main class="settings-main">
            <section class="settings-loading-card">
              <div class="settings-loading-bar"></div>
              <div class="settings-loading-bar short"></div>
              <div class="settings-loading-bar tall"></div>
            </section>
          </main>
        </div>
      `;
      return;
    }

    if (!state.schema || !state.config) {
      container.innerHTML = `
        <div class="route-placeholder-shell">
          <div class="route-placeholder-card">
            <p class="panel-eyebrow">Phase 9</p>
            <h1>Settings Unavailable</h1>
            <p>${escapeHtml(state.error || "The configuration service did not return a usable schema.")}</p>
            <div class="route-placeholder-actions">
              <button type="button" class="auth-secondary-button" data-role="reload-settings">Retry</button>
              <button type="button" class="auth-secondary-button" data-role="go-workspace">Back to Workspace</button>
              <button type="button" class="auth-secondary-button" data-role="go-auth">Auth</button>
            </div>
          </div>
        </div>
      `;
      container.querySelector("[data-role='reload-settings']")?.addEventListener("click", () => refresh());
      container.querySelector("[data-role='go-workspace']")?.addEventListener("click", () => options.onWorkspace?.());
      container.querySelector("[data-role='go-auth']")?.addEventListener("click", () => options.onAuth?.());
      return;
    }

    container.innerHTML = `
      <div class="settings-shell">
        <aside class="settings-sidebar">
          <div class="settings-sidebar-card">
            <p class="panel-eyebrow">Production Settings</p>
            <h1>KAIJU Settings</h1>
            <p>Production control center for account, appearance, AI, simulation, memory, automation, developer tools, and safety-gated maintenance.</p>
          </div>

          <div class="settings-sidebar-card settings-sidebar-card--meta">
            <div class="settings-mini-stat">
              <span>Auth</span>
              <strong>${escapeHtml(authLinked ? providerName : "Not linked")}</strong>
            </div>
            <div class="settings-mini-stat">
              <span>Config Path</span>
              <strong>${escapeHtml(state.configPath)}</strong>
            </div>
            <div class="settings-mini-stat">
              <span>Coverage</span>
              <strong>${coverageCount} top-level sections</strong>
            </div>
            <div class="settings-mini-stat">
              <span>Schema</span>
              <strong>v${escapeHtml(state.schemaVersion || "?")}</strong>
            </div>
            <div class="settings-mini-stat">
              <span>Gateway</span>
              <strong>${escapeHtml(state.gatewayState?.status?.gateway_state || "stopped")}</strong>
            </div>
            <div class="settings-mini-stat">
              <span>Platforms</span>
              <strong>${escapeHtml(String(state.gatewayState?.counts?.connected ?? 0))} connected</strong>
            </div>
          </div>

          <nav class="settings-sidebar-nav" aria-label="Settings panels">
            ${PANEL_DEFS.map((panel) => {
              const badge = panel.id === "advanced"
                ? advancedCoverage
                : panel.sectionKeys.length;
              return `
                <button
                  type="button"
                  class="settings-nav-button ${panel.id === state.panelId ? "is-active" : ""}"
                  data-panel-id="${escapeHtml(panel.id)}"
                >
                  <span>
                    <strong>${escapeHtml(panel.title)}</strong>
                    <small>${escapeHtml(panel.summary)}</small>
                  </span>
                  <em>${badge}</em>
                </button>
              `;
            }).join("")}
          </nav>

          <div class="settings-sidebar-card settings-sidebar-card--actions">
            <button type="button" class="auth-primary-button" data-role="go-workspace" ${authLinked ? "" : "disabled"}>Back to Workspace</button>
            <button type="button" class="auth-secondary-button" data-role="go-auth">Auth</button>
            <button type="button" class="auth-secondary-button" data-role="go-gateway">Gateway</button>
            <button type="button" class="auth-secondary-button" data-role="go-dashboard">Dashboard</button>
            <button type="button" class="auth-secondary-button" data-role="reload-settings">Refresh</button>
          </div>
        </aside>

        <main class="settings-main">
          <header class="settings-hero">
            <div>
              <p class="panel-eyebrow">Configuration Dashboard</p>
              <h2>${escapeHtml(current.title)}</h2>
              <p>${escapeHtml(current.summary)}</p>
            </div>
            <div class="settings-hero-actions">
              <span class="settings-save-badge ${saveToneClass(state.saveState)}" data-role="save-badge">${escapeHtml(state.saveMessage)}</span>
              <button type="button" class="auth-secondary-button" data-role="go-workspace" ${authLinked ? "" : "disabled"}>Back</button>
              <button type="button" class="auth-secondary-button" data-role="reset-config">Reset Defaults</button>
            </div>
          </header>

          <section class="settings-overview-grid">
            <article class="settings-overview-card">
              <span>Saved File</span>
              <strong>${escapeHtml(state.configPath)}</strong>
              <p>Every field here writes back to the same <code>config.yaml</code> the Caspian CLI uses.</p>
            </article>
            <article class="settings-overview-card">
              <span>Section Coverage</span>
              <strong>${coverageCount} groups represented</strong>
              <p>Curated tabs cover the common controls, and the advanced tab exposes the remaining ${advancedCoverage} top-level sections.</p>
            </article>
            <article class="settings-overview-card">
              <span>Validation</span>
              <strong>${issueCount === 0 ? "Healthy" : `${issueCount} issue${issueCount === 1 ? "" : "s"}`}</strong>
              <p>${issueCount === 0 ? "No structural config warnings were reported." : "Structural issues returned by validate_config_structure() are listed below."}</p>
            </article>
          </section>

          ${issueCount ? `
            <section class="settings-issues">
              <header class="settings-group-head">
                <div>
                  <p class="panel-eyebrow">Validation</p>
                  <h2>Config Issues</h2>
                </div>
                <p>These come directly from <code>validate_config_structure()</code> so the web UI mirrors CLI diagnostics.</p>
              </header>
              <div class="settings-issue-list">
                ${state.issues.map((issue) => `
                  <article class="settings-issue-card ${issueToneClass(issue.severity)}">
                    <strong>${escapeHtml((issue.severity || "warning").toUpperCase())}</strong>
                    <p>${escapeHtml(issue.message || "")}</p>
                    ${issue.suggestion ? `<small>${escapeHtml(issue.suggestion)}</small>` : ""}
                  </article>
                `).join("")}
              </div>
            </section>
          ` : ""}

          <section class="settings-panel-stage">
            ${current.render({
              schema: state.schema,
              config: state.config,
              raw: state.raw,
              authStatus: state.authStatus,
              modelState: state.modelState,
              toolState: state.toolState,
              skillsState: state.skillsState,
              pluginsState: state.pluginsState,
              gatewayState: state.gatewayState,
            })}
          </section>
        </main>
      </div>
    `;

    if (state.panelId === "skills" && !state.skillsState.hubLoaded && !state.skillsState.loadingHub) {
      setTimeout(() => {
        loadSkillsHub(state.skillsState.query, state.skillsState.sourceFilter, state.skillsState.page);
      }, 0);
    }

    container.querySelectorAll("[data-panel-id]").forEach((button) => {
      button.addEventListener("click", () => {
        state.panelId = button.dataset.panelId || state.panelId;
        render();
      });
    });

    container.querySelectorAll("[data-role='go-auth']").forEach((button) => {
      button.addEventListener("click", () => options.onAuth?.());
    });
    container.querySelectorAll("[data-role='go-gateway']").forEach((button) => {
      button.addEventListener("click", () => options.onGateway?.());
    });
    container.querySelectorAll("[data-role='go-dashboard']").forEach((button) => {
      button.addEventListener("click", () => options.onDashboard?.());
    });
    container.querySelectorAll("[data-role='go-workspace']").forEach((button) => {
      button.addEventListener("click", () => options.onWorkspace?.());
    });
    container.querySelectorAll("[data-role='reload-settings']").forEach((button) => {
      button.addEventListener("click", () => refresh());
    });
    container.querySelectorAll("[data-role='reset-config']").forEach((button) => {
      button.addEventListener("click", () => handleReset());
    });
    container.querySelectorAll("[data-config-path]").forEach((field) => {
      field.addEventListener("change", (event) => handleFieldMutation(event.currentTarget));
    });
    container.querySelectorAll("[data-role='select-model-provider']").forEach((button) => {
      button.addEventListener("click", () => setSelectedModelProvider(button.dataset.providerId));
    });
    container.querySelector("[data-role='model-search']")?.addEventListener("input", (event) => {
      setModelSearch(event.currentTarget.value);
    });
    container.querySelectorAll("[data-model-switch-provider]").forEach((button) => {
      button.addEventListener("click", () => persistModelSwitch({
        provider: button.dataset.modelSwitchProvider,
        model: button.dataset.modelSwitchModel,
      }));
    });
    container.querySelectorAll("[data-role='aux-provider']").forEach((field) => {
      field.addEventListener("change", (event) => {
        const task = event.currentTarget.dataset.auxTask;
        updateAuxiliaryDraft(task, "provider", event.currentTarget.value);
        render();
      });
    });
    container.querySelectorAll("[data-role='aux-model']").forEach((field) => {
      field.addEventListener("input", (event) => {
        const task = event.currentTarget.dataset.auxTask;
        updateAuxiliaryDraft(task, "model", event.currentTarget.value);
      });
    });
    container.querySelectorAll("[data-role='aux-save']").forEach((button) => {
      button.addEventListener("click", () => {
        const task = button.dataset.auxTask;
        const draft = state.modelState.auxiliaryDrafts[task] ?? { provider: "auto", model: "" };
        persistAuxiliaryPatch(
          {
            task,
            provider: draft.provider,
            model: draft.model,
          },
          `${task} auxiliary model saved.`
        );
      });
    });
    container.querySelector("[data-role='aux-reset-all']")?.addEventListener("click", () => {
      persistAuxiliaryPatch({ reset_all: true }, "Reset all auxiliary tasks to auto.");
    });
    container.querySelector("[data-role='skills-query']")?.addEventListener("input", (event) => {
      state.skillsState.query = event.currentTarget.value;
    });
    container.querySelector("[data-role='skills-source']")?.addEventListener("change", (event) => {
      state.skillsState.sourceFilter = event.currentTarget.value;
    });
    container.querySelector("[data-role='skills-search']")?.addEventListener("click", () => {
      loadSkillsHub(state.skillsState.query, state.skillsState.sourceFilter, 1);
    });
    container.querySelector("[data-role='skills-browse']")?.addEventListener("click", () => {
      state.skillsState.query = "";
      loadSkillsHub("", state.skillsState.sourceFilter, 1);
    });
    container.querySelector("[data-role='skills-refresh-installed']")?.addEventListener("click", () => {
      refreshInstalledSkills();
    });
    container.querySelectorAll("[data-role='skills-page']").forEach((button) => {
      button.addEventListener("click", () => {
        loadSkillsHub(state.skillsState.query, state.skillsState.sourceFilter, Number.parseInt(button.dataset.page || "1", 10));
      });
    });
    container.querySelectorAll("[data-role='skill-install']").forEach((button) => {
      button.addEventListener("click", () => {
        persistSkillInstall(button.dataset.skillIdentifier, button.dataset.skillForce === "true");
      });
    });
    container.querySelectorAll("[data-role='skill-uninstall']").forEach((button) => {
      button.addEventListener("click", () => {
        persistSkillUninstall(button.dataset.skillName);
      });
    });
    container.querySelectorAll("[data-role='skill-toggle']").forEach((button) => {
      button.addEventListener("click", () => {
        persistSkillToggle(button.dataset.skillName, button.dataset.skillEnable === "true");
      });
    });
    container.querySelector("[data-role='plugin-install-identifier']")?.addEventListener("input", (event) => {
      state.pluginsState.installIdentifier = event.currentTarget.value;
    });
    container.querySelector("[data-role='plugin-install-enable']")?.addEventListener("change", (event) => {
      state.pluginsState.installEnable = !!event.currentTarget.checked;
      render();
    });
    container.querySelector("[data-role='plugin-install-submit']")?.addEventListener("click", () => {
      persistPluginInstall();
    });
    container.querySelector("[data-role='plugins-refresh']")?.addEventListener("click", () => {
      refreshPlugins();
    });
    container.querySelectorAll("[data-role='plugin-toggle']").forEach((button) => {
      button.addEventListener("click", () => {
        persistPluginToggle(button.dataset.pluginName, button.dataset.pluginEnable === "true");
      });
    });
    container.querySelectorAll("[data-role='plugin-update']").forEach((button) => {
      button.addEventListener("click", () => {
        persistPluginUpdate(button.dataset.pluginName);
      });
    });
    container.querySelectorAll("[data-role='plugin-remove']").forEach((button) => {
      button.addEventListener("click", () => {
        persistPluginDelete(button.dataset.pluginName);
      });
    });
    container.querySelector("[data-role='gateway-refresh']")?.addEventListener("click", () => {
      refreshGatewayState();
    });
    container.querySelector("[data-role='gateway-start']")?.addEventListener("click", () => {
      startGatewayRuntime();
    });
    container.querySelector("[data-role='gateway-stop']")?.addEventListener("click", () => {
      stopGatewayRuntime();
    });
    container.querySelectorAll("[data-role='gateway-platform-enabled']").forEach((field) => {
      field.addEventListener("change", (event) => {
        const platformId = event.currentTarget.dataset.platformId;
        const checked = !!event.currentTarget.checked;
        updateGatewayDraft(platformId, { enabled: checked });
      });
    });
    container.querySelectorAll("[data-role='gateway-platform-prop']").forEach((field) => {
      field.addEventListener("change", (event) => {
        const platformId = event.currentTarget.dataset.platformId;
        const prop = event.currentTarget.dataset.prop;
        updateGatewayDraft(platformId, { [prop]: event.currentTarget.value });
      });
    });
    container.querySelectorAll("[data-role='gateway-platform-prop-bool']").forEach((field) => {
      field.addEventListener("change", (event) => {
        const platformId = event.currentTarget.dataset.platformId;
        const prop = event.currentTarget.dataset.prop;
        updateGatewayDraft(platformId, { [prop]: !!event.currentTarget.checked });
      });
    });
    container.querySelectorAll("[data-role='gateway-text']").forEach((field) => {
      field.addEventListener("input", (event) => {
        const platformId = event.currentTarget.dataset.platformId;
        const key = event.currentTarget.dataset.textKey;
        updateGatewayDraft(platformId, (draft) => ({
          textValues: {
            ...(draft.textValues ?? {}),
            [key]: event.currentTarget.value,
          },
        }));
      });
    });
    container.querySelectorAll("[data-role='gateway-secret']").forEach((field) => {
      field.addEventListener("input", (event) => {
        const platformId = event.currentTarget.dataset.platformId;
        const envKey = event.currentTarget.dataset.envKey;
        updateGatewayDraft(platformId, (draft) => ({
          secrets: {
            ...(draft.secrets ?? {}),
            [envKey]: event.currentTarget.value,
          },
        }));
      });
    });
    container.querySelectorAll("[data-role='gateway-section-bool']").forEach((field) => {
      field.addEventListener("change", (event) => {
        const platformId = event.currentTarget.dataset.platformId;
        const key = event.currentTarget.dataset.sectionKey;
        updateGatewayDraft(platformId, (draft) => ({
          section: {
            ...(draft.section ?? {}),
            [key]: !!event.currentTarget.checked,
          },
        }));
      });
    });
    container.querySelectorAll("[data-role='gateway-section-text']").forEach((field) => {
      field.addEventListener("input", (event) => {
        const platformId = event.currentTarget.dataset.platformId;
        const key = event.currentTarget.dataset.sectionKey;
        updateGatewayDraft(platformId, (draft) => ({
          section: {
            ...(draft.section ?? {}),
            [key]: event.currentTarget.value,
          },
        }));
      });
    });
    container.querySelectorAll("[data-role='gateway-platform-save']").forEach((button) => {
      button.addEventListener("click", () => {
        persistGatewayPlatform(button.dataset.platformId);
      });
    });
    container.querySelectorAll("[data-role='open-gateway-dashboard']").forEach((button) => {
      button.addEventListener("click", () => options.onGateway?.());
    });
    container.querySelectorAll("[data-role='open-tool-detail']").forEach((button) => {
      button.addEventListener("click", () => openToolDetail(button.dataset.toolId));
    });
    container.querySelectorAll("[data-role='tool-close']").forEach((button) => {
      button.addEventListener("click", () => closeToolDetail());
    });
    container.querySelectorAll("[data-role='toggle-tool']").forEach((button) => {
      button.addEventListener("click", () => {
        persistToolConfig(
          {
            toolset: button.dataset.toolId,
            enabled: button.dataset.toolEnable === "true",
          },
          `${button.dataset.toolEnable === "true" ? "Enabled" : "Disabled"} ${button.dataset.toolId}.`
        );
      });
    });
    container.querySelectorAll("[data-role='tool-select-provider']").forEach((button) => {
      button.addEventListener("click", () => {
        selectToolProvider(button.dataset.toolId, button.dataset.providerId);
      });
    });
    container.querySelectorAll("[data-role='tool-env-field']").forEach((field) => {
      field.addEventListener("input", (event) => {
        updateToolEnvDraft(
          event.currentTarget.dataset.toolId,
          event.currentTarget.dataset.envKey,
          event.currentTarget.value
        );
      });
    });
    container.querySelectorAll("[data-role='tool-save-provider']").forEach((button) => {
      button.addEventListener("click", () => {
        const toolId = button.dataset.toolId;
        const providerId = state.toolState.providerDrafts?.[toolId] || "";
        const payload = { toolset: toolId };
        if (providerId) {
          payload.provider_id = providerId;
        }
        persistToolConfig(payload, `${toolId} configuration saved.`);
      });
    });
    container.querySelectorAll("[data-role='tool-save-env']").forEach((button) => {
      button.addEventListener("click", () => {
        persistToolEnv(button.dataset.toolId);
      });
    });
    container.querySelector("[data-role='mcp-add-server']")?.addEventListener("click", () => addMcpDraft());
    container.querySelector("[data-role='mcp-save-list']")?.addEventListener("click", () => {
      persistMcpDrafts();
    });
    container.querySelectorAll("[data-role='mcp-remove-server']").forEach((button) => {
      button.addEventListener("click", () => removeMcpDraft(Number.parseInt(button.dataset.index || "-1", 10)));
    });
    container.querySelectorAll("[data-role='mcp-field']").forEach((field) => {
      field.addEventListener("input", (event) => {
        const nextValue = event.currentTarget.dataset.field === "enabled"
          ? event.currentTarget.value === "true"
          : event.currentTarget.value;
        updateMcpDraft(
          Number.parseInt(event.currentTarget.dataset.index || "-1", 10),
          event.currentTarget.dataset.field,
          nextValue
        );
      });
      field.addEventListener("change", (event) => {
        const nextValue = event.currentTarget.dataset.field === "enabled"
          ? event.currentTarget.value === "true"
          : event.currentTarget.value;
        updateMcpDraft(
          Number.parseInt(event.currentTarget.dataset.index || "-1", 10),
          event.currentTarget.dataset.field,
          nextValue
        );
        render();
      });
    });
  }

  refresh();

  return {
    destroy() {
      disposed = true;
    },
  };
}
