const SUGGESTIONS = [
  "Help me plan a 50mm shelled sphere before building it",
  "Compose a bracket with two mounting bosses",
  "Search OpenXY bracket CAD",
  "Build a gyroid-filled cylinder for airflow tests",
];

const HISTORY_KEY = "kaiju.ai.commandHistory";
const FAVORITES_KEY = "kaiju.ai.commandFavorites";

const SEND_ICON = `
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="M4 11.5 20 4l-6.2 16-2.3-6.7L4 11.5Z"></path>
    <path d="m11.5 13.3 4.2-4.2"></path>
  </svg>
`;

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function isJsonLike(value) {
  const trimmed = String(value || "").trim();
  return trimmed.startsWith("{") || trimmed.startsWith("[");
}

function cleanDisplayText(value) {
  return String(value ?? "")
    .replaceAll("Ã¢â‚¬â€", "-")
    .replaceAll("â€”", "-")
    .replaceAll("Ã¢â‚¬Â¦", "...")
    .replaceAll("â€¦", "...");
}

function highlightEngineeringValues(safeText) {
  return String(safeText || "").replace(
    /\b(-?\d+(?:\.\d+)?)\s*(mm|cm|m|kg|g|n|kn|pa|kpa|mpa|deg|rpm|hz|ms|s|%|tris|verts|cm3)\b/gi,
    '<span class="eng-value">$1 $2</span>'
  );
}

export function detectSpecMode(text = "", state = {}) {
  const value = `${text} ${state.selectedId || ""}`.toLowerCase();
  const signals = [
    "load", "stress", "pressure", "fea", "cfd", "cht", "thermal", "flow", "velocity",
    "nozzle", "bracket", "airfoil", "wing", "motor", "heat exchanger", "lattice",
    "material", "aluminum", "steel", "titanium", "force", "mpa", "newton", "pound", "psi",
  ];
  return signals.some((signal) => value.includes(signal));
}

function extractSpecDraft(text = "", state = {}) {
  const value = String(text || "");
  const metric = (regex) => value.match(regex)?.[0] || "";
  const selected = state.selectedId ? state.objects?.[state.selectedId] : null;
  const material = value.match(/\b(aluminum|aluminium|steel|titanium|pla|abs|nylon|copper|inconel|carbon)\b/i)?.[0] || "";
  return {
    target: selected?.label || selected?.objectId || state.selectedId || "New design",
    material,
    load: metric(/\b\d+(?:\.\d+)?\s*(?:n|kn|lbf|pounds?|kg)\b/i),
    pressure: metric(/\b\d+(?:\.\d+)?\s*(?:pa|kpa|mpa|psi|bar)\b/i),
    velocity: metric(/\b\d+(?:\.\d+)?\s*(?:m\/s|ms|mph|km\/h)\b/i),
    dimension: metric(/\b\d+(?:\.\d+)?\s*(?:mm|cm|m)\b/i),
  };
}

function missingSpecFields(spec) {
  const missing = [];
  if (!spec.material) missing.push("material");
  if (!spec.load && !spec.pressure && !spec.velocity) missing.push("load / pressure / velocity");
  if (!spec.dimension) missing.push("key dimension");
  return missing;
}

function solverProgressItems(state = {}) {
  const progress = state.reports?.simProgress;
  if (progress) {
    const label = progress.stage || progress.phase || progress.type || "Solver";
    const percent = Number(progress.percent ?? progress.progress ?? 0);
    return [{ label, percent: Number.isFinite(percent) ? Math.max(0, Math.min(100, percent)) : 0 }];
  }
  const feedItems = (state.feed || []).filter((item) => /fea|cfd|cht|simulation|topology/i.test(`${item.label} ${item.kind}`)).slice(-3);
  return feedItems.map((item, index) => ({ label: item.label, percent: Math.min(100, 35 + index * 25) }));
}

function isNoisyFeedItem(item = {}) {
  const label = String(item.label || "").toLowerCase();
  const payload = typeof item.payload === "string"
    ? item.payload
    : JSON.stringify(item.payload ?? "");
  const body = payload.toLowerCase();

  if (label === "assembly" && body.includes("camera_update complete")) return true;
  if (label === "context graph" && body.includes("visualization refreshed")) return true;
  if (label === "assembly bom" && body.includes("row(s)")) return true;
  if (label === "pattern library" && body.includes("pattern(s) available")) return true;
  if (label === "reference cem" && body.includes("modules are ready")) return true;
  return false;
}

function formatFileSize(bytes) {
  const size = Number(bytes || 0);
  if (!Number.isFinite(size) || size <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(size) / Math.log(1024)), units.length - 1);
  return `${(size / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function readStoredList(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "[]");
    return Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];
  } catch {
    localStorage.removeItem(key);
    return [];
  }
}

function visibleMemoryItems(items = []) {
  return items.filter((item) => !/ai selector|click a model area/i.test(item));
}

export function createAiBarPanel(container, callbacks) {
  let commandHistory = readStoredList(HISTORY_KEY);
  let favorites = readStoredList(FAVORITES_KEY);
  let historyCursor = -1;
  let lastState = {};

  container.innerHTML = `
    <div class="ai-panel">
      <div class="ai-panel-header">
        <div>
          <p class="panel-eyebrow">Caspian</p>
          <h3>Orchestrator</h3>
        </div>
        <span class="status-chip" data-role="connection-chip" data-state="connecting">
          <span class="status-dot"></span><span>Connecting</span>
        </span>
      </div>
      <div class="ai-command-strip" aria-label="AI actions">
        <button type="button" class="ghost-button" data-role="clear">Clear</button>
        <button type="button" class="ghost-button ai-build-button" data-role="build" disabled>Build</button>
        <button type="button" class="ghost-button" data-role="autopilot" disabled>Autopilot</button>
        <button type="button" class="ghost-button" data-role="multimodal" disabled>Multimodal</button>
        <button type="button" class="ghost-button" data-role="spatial" disabled>Blue Edit</button>
        <button type="button" class="ghost-button" data-role="voice">Voice</button>
        <button type="button" class="ghost-button" data-role="search" disabled>CAD Search</button>
      </div>
      <div class="suggestion-row" data-role="suggestions"></div>
      <div class="spec-card" data-role="spec-card" hidden></div>
      <div class="ai-memory-row" data-role="ai-memory"></div>
      <div class="feed" data-role="feed"></div>
      <div class="ai-compose">
        <label class="ai-input-wrap ai-input-wrap--with-upload">
          <span>Message Caspian</span>
          <div class="message-upload-shell">
            <textarea
              data-role="input"
              placeholder="Chat with Caspian about the design, constraints, materials, simulations, or next build step..."
            ></textarea>
            <button type="button" class="asset-upload-button" data-role="asset-upload" aria-label="Upload any file">
              <span data-role="asset-file-label">Any file type</span>
            </button>
            <button type="button" class="asset-clear-button" data-role="asset-clear" hidden aria-label="Clear uploaded file">×</button>
            <button type="button" class="action-button send-icon-button" data-role="send" aria-label="Send chat message" disabled>${SEND_ICON}</button>
          </div>
          <input data-role="asset-file" class="asset-file-input" type="file" />
          <input data-role="asset-path" type="hidden" />
        </label>
      </div>
    </div>
  `;

  const feed = container.querySelector("[data-role='feed']");
  const input = container.querySelector("[data-role='input']");
  const assetPathInput = container.querySelector("[data-role='asset-path']");
  const assetFileInput = container.querySelector("[data-role='asset-file']");
  const assetUploadButton = container.querySelector("[data-role='asset-upload']");
  const assetClearButton = container.querySelector("[data-role='asset-clear']");
  const assetFileLabel = container.querySelector("[data-role='asset-file-label']");
  const connChip = container.querySelector("[data-role='connection-chip']");
  const modeChip = container.querySelector("[data-role='mode-chip']");
  const modeCopy = container.querySelector("[data-role='mode-copy']");
  const specCard = container.querySelector("[data-role='spec-card']");
  const suggestionsRow = container.querySelector("[data-role='suggestions']");
  const memoryRow = container.querySelector("[data-role='ai-memory']");
  const actionButtons = [...container.querySelectorAll("[data-role='send'], [data-role='build'], [data-role='autopilot'], [data-role='multimodal'], [data-role='spatial'], [data-role='search']")];

  function syncComposeState() {
    const hasText = input.value.trim().length > 0;
    actionButtons.forEach((button) => {
      button.disabled = !hasText;
    });
    container.querySelector(".ai-compose")?.classList.toggle("is-ready", hasText);
    renderSpecPreview(lastState);
  }

  function persistMemory() {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(commandHistory.slice(0, 12)));
    localStorage.setItem(FAVORITES_KEY, JSON.stringify(favorites.slice(0, 12)));
  }

  function rememberCommand(text) {
    if (!text) return;
    commandHistory = [text, ...commandHistory.filter((item) => item !== text)].slice(0, 12);
    historyCursor = -1;
    persistMemory();
  }

  function setDraft(text) {
    input.value = text || "";
    input.focus();
    syncComposeState();
  }

  function contextSuggestions(state = {}) {
    const selected = state.selectedId ? state.objects?.[state.selectedId] : null;
    const dynamic = selected ? [
      `Interrogate ${selected.label || state.selectedId} for wall thickness`,
      `Schedule overnight mass optimization for ${selected.label || state.selectedId}`,
    ] : [
      "Ask Caspian what this workspace can do",
      "Schedule a 6 hour lightweight optimization",
    ];
    return [...dynamic, ...SUGGESTIONS].slice(0, 7);
  }

  function renderCommandMemory(state = {}) {
    suggestionsRow.innerHTML = contextSuggestions(state).map((suggestion) =>
      `<button type="button" class="suggestion-button" data-draft="${escapeHtml(suggestion)}">${escapeHtml(suggestion)}</button>`
    ).join("");
    const shownFavorites = visibleMemoryItems(favorites).slice(0, 4);
    const shownHistory = visibleMemoryItems(commandHistory).slice(0, 4);
    memoryRow.innerHTML = `
      ${shownFavorites.map((item) => `<button type="button" class="suggestion-button favorite" data-draft="${escapeHtml(item)}">Fav ${escapeHtml(item)}</button>`).join("")}
      ${shownHistory.map((item) => `<button type="button" class="suggestion-button history" data-draft="${escapeHtml(item)}">${escapeHtml(item)}</button>`).join("")}
      ${input.value.trim() ? `<button type="button" class="suggestion-button" data-role="favorite-current">Bookmark</button>` : ""}
    `;
  }

  function renderSpecPreview(state = {}) {
    const text = input.value.trim();
    const isSpec = detectSpecMode(text, state);
    if (modeChip) {
      modeChip.textContent = isSpec ? "Physics Spec Mode" : "AI Assist";
      modeChip.dataset.mode = isSpec ? "physics" : "assist";
    }
    if (modeCopy) {
      modeCopy.textContent = isSpec
        ? "Caspian is extracting constraints before execution."
        : "Natural chat first. Build when you are ready.";
    }

    const latestPlan = state.reports?.gslPlan || state.reports?.autonomousDesignResult || null;
    const shouldShow = isSpec || latestPlan || state.reports?.simProgress;
    if (!shouldShow) {
      specCard.hidden = true;
      specCard.innerHTML = "";
      return;
    }

    const spec = extractSpecDraft(text, state);
    const missing = missingSpecFields(spec);
    const progress = solverProgressItems(state);
    const planTitle = latestPlan?.label || latestPlan?.plan_intent?.object_type || latestPlan?.summary || "Engineering spec draft";
    specCard.hidden = false;
    specCard.innerHTML = `
      <div class="spec-card-header">
        <div>
          <span class="panel-eyebrow">Spec Card</span>
          <strong>${escapeHtml(planTitle)}</strong>
        </div>
        <button type="button" class="ghost-button" data-role="collapse-spec">Collapse</button>
      </div>
      <div class="spec-card-grid">
        <label>Target<input data-role="spec-target" value="${escapeHtml(spec.target)}" /></label>
        <label>Material<input data-role="spec-material" value="${escapeHtml(spec.material)}" placeholder="aluminum_6061" /></label>
        <label>Load<input data-role="spec-load" value="${escapeHtml(spec.load || spec.pressure || spec.velocity)}" placeholder="500 N / 35 m/s" /></label>
        <label>Dimension<input data-role="spec-dimension" value="${escapeHtml(spec.dimension)}" placeholder="50 mm" /></label>
      </div>
      ${missing.length ? `<div class="spec-clarification">Need ${escapeHtml(missing.join(", "))} before a high-confidence solver run.</div>` : `<div class="spec-clarification is-ready">Spec has enough detail for a first pass.</div>`}
      <div class="spec-progress" data-role="solver-progress">
        ${progress.length ? progress.map((item) => `
          <div class="spec-progress-row">
            <span>${escapeHtml(item.label)}</span>
            <b style="--progress:${Number(item.percent) || 0}%"></b>
            <em>${Math.round(Number(item.percent) || 0)}%</em>
          </div>
        `).join("") : `<span>No active solver loop yet.</span>`}
      </div>
      <div class="spec-thumbnail" aria-label="Realtime thumbnail preview">
        <span></span><span></span><span></span><strong>Live thumbnail</strong>
      </div>
    `;
    specCard.querySelector("[data-role='collapse-spec']")?.addEventListener("click", () => {
      specCard.hidden = true;
    });
  }

  container.addEventListener("click", (event) => {
    const draftButton = event.target.closest("[data-draft]");
    if (draftButton) {
      setDraft(draftButton.dataset.draft || "");
      return;
    }
    if (event.target.closest("[data-role='favorite-current']")) {
      const text = input.value.trim();
      if (text && !favorites.includes(text)) {
        favorites = [text, ...favorites].slice(0, 12);
        persistMemory();
        renderCommandMemory();
      }
    }
  });

  assetUploadButton?.addEventListener("click", () => assetFileInput?.click());
  assetClearButton?.addEventListener("click", () => {
    assetPathInput.value = "";
    if (assetFileInput) assetFileInput.value = "";
    if (assetFileLabel) assetFileLabel.textContent = "Any file type";
    assetUploadButton?.removeAttribute("title");
    assetClearButton.hidden = true;
    assetUploadButton?.classList.remove("is-uploaded", "is-uploading", "is-error");
  });
  assetFileInput?.addEventListener("change", async () => {
    const file = assetFileInput.files?.[0];
    if (!file) return;
    assetPathInput.value = "";
    assetClearButton.hidden = false;
    assetUploadButton?.classList.remove("is-uploaded", "is-error");
    assetUploadButton?.classList.add("is-uploading");
    if (assetFileLabel) assetFileLabel.textContent = `Uploading ${file.name}...`;
    try {
      const uploaded = await callbacks.onUploadAsset?.(file);
      assetPathInput.value = uploaded?.path || "";
      if (assetFileLabel) assetFileLabel.textContent = `${uploaded?.name || file.name} - ${formatFileSize(uploaded?.size || file.size)}`;
      assetUploadButton?.setAttribute("title", uploaded?.path || file.name);
      assetUploadButton?.classList.remove("is-uploading");
      assetUploadButton?.classList.add("is-uploaded");
    } catch (error) {
      assetPathInput.value = "";
      if (assetFileLabel) assetFileLabel.textContent = `Upload failed - ${file.name}`;
      assetUploadButton?.classList.remove("is-uploading", "is-uploaded");
      assetUploadButton?.classList.add("is-error");
    }
  });

  const send = (mode = "ai") => {
    const text = input.value.trim();
    const assetPath = assetPathInput.value.trim();
    if (!text) {
      input.focus();
      syncComposeState();
      return;
    }

    if (mode === "search") callbacks.onCadSearch?.(text);
    else if (mode === "build") callbacks.onBuild?.(text);
    else if (mode === "autopilot") callbacks.onAutopilot?.(text);
    else if (mode === "multimodal") callbacks.onMultimodal?.(text, assetPath);
    else if (mode === "spatial") callbacks.onSpatialEdit?.(text);
    else callbacks.onSend?.(text);

    rememberCommand(text);
    input.value = "";
    syncComposeState();
    renderCommandMemory();
  };

  container.querySelector("[data-role='send']")?.addEventListener("click", () => send("ai"));
  container.querySelector("[data-role='build']")?.addEventListener("click", () => send("build"));
  container.querySelector("[data-role='autopilot']")?.addEventListener("click", () => send("autopilot"));
  container.querySelector("[data-role='multimodal']")?.addEventListener("click", () => send("multimodal"));
  container.querySelector("[data-role='spatial']")?.addEventListener("click", () => send("spatial"));
  container.querySelector("[data-role='voice']")?.addEventListener("click", () => callbacks.onVoiceInput?.());
  container.querySelector("[data-role='search']")?.addEventListener("click", () => send("search"));
  container.querySelector("[data-role='clear']")?.addEventListener("click", () => {
    setDraft("");
    callbacks.onClearFeed?.();
  });

  input.addEventListener("input", () => {
    syncComposeState();
    renderCommandMemory();
    renderSpecPreview(lastState);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send("ai");
    } else if (event.key === "ArrowUp" && !input.value.trim() && commandHistory.length > 0) {
      event.preventDefault();
      historyCursor = Math.min(historyCursor + 1, commandHistory.length - 1);
      setDraft(commandHistory[historyCursor] || "");
    } else if (event.key === "ArrowDown" && historyCursor >= 0) {
      event.preventDefault();
      historyCursor -= 1;
      setDraft(historyCursor >= 0 ? commandHistory[historyCursor] : "");
    }
  });

  syncComposeState();
  renderCommandMemory();

  return {
    focus() { input.focus(); },
    setDraft,
    update(state) {
      lastState = state;
      const status = state.connection.ai;
      connChip.dataset.state = status;
      connChip.querySelector("span:last-child").textContent =
        status === "online" ? "Caspian Online" : status === "connecting" ? "Connecting" : status;
      renderCommandMemory(state);
      renderSpecPreview(state);

      const visibleFeed = (state.feed || []).filter((item) => !isNoisyFeedItem(item)).slice(-18);

      if (visibleFeed.length === 0) {
        feed.innerHTML = `
          <div class="empty-state empty-state--ai">
            <strong>Start a design conversation</strong>
            <span>Chat first to plan, critique, or iterate. Press Build only when you want Caspian to create geometry.</span>
          </div>
        `;
        return;
      }

      feed.innerHTML = visibleFeed.map((item) => {
        const body = typeof item.payload === "string"
          ? item.payload
          : JSON.stringify(item.payload, null, 2);
        const safeBody = escapeHtml(cleanDisplayText(body));
        return `
          <article class="feed-item" data-kind="${escapeHtml(item.kind)}">
            <div class="feed-item-header">
              <span>${escapeHtml(cleanDisplayText(item.label))}</span>
              <span>${escapeHtml(item.time)}</span>
            </div>
            ${isJsonLike(body) ? `<pre>${safeBody}</pre>` : `<p>${highlightEngineeringValues(safeBody)}</p>`}
          </article>
        `;
      }).join("");
      feed.scrollTop = feed.scrollHeight;
    },
  };
}
