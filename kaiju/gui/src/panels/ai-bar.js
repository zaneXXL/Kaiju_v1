const SUGGESTIONS = [
  "Create a 50mm sphere and shell it to 3mm",
  "Compose a bracket with two mounting bosses",
  "Search OpenXY bracket CAD",
  "Build a gyroid-filled cylinder for airflow tests"
];

export function createAiBarPanel(container, callbacks) {
  container.innerHTML = `
    <div class="ai-panel">
      <div class="ai-panel-header">
        <div>
          <p class="panel-eyebrow">AI Bridge</p>
          <h3>Orchestrator</h3>
        </div>
        <span class="status-chip" data-role="connection-chip" data-state="connecting">
          <span class="status-dot"></span><span>Connecting</span>
        </span>
      </div>
      <div class="suggestion-row" data-role="suggestions"></div>
      <div class="feed" data-role="feed"></div>
      <div class="ai-compose">
        <textarea
          data-role="input"
          placeholder="Ask KAIJU to generate geometry, search CAD, or critique the selected design… (Ctrl+Enter to send)"
        ></textarea>
        <input
          data-role="asset-path"
          type="text"
          placeholder="Optional asset path for multimodal prompts"
        />
        <div class="ai-compose-actions">
          <button type="button" class="action-button" data-role="send">Send ↵</button>
          <button type="button" class="ghost-button" data-role="autopilot">Autopilot</button>
          <button type="button" class="ghost-button" data-role="multimodal">Multimodal</button>
          <button type="button" class="ghost-button" data-role="spatial">Blue Edit</button>
          <button type="button" class="ghost-button" data-role="search">CAD Search</button>
          <button type="button" class="ghost-button" data-role="clear">Clear</button>
        </div>
      </div>
    </div>
  `;

  const feed           = container.querySelector("[data-role='feed']");
  const input          = container.querySelector("[data-role='input']");
  const assetPathInput = container.querySelector("[data-role='asset-path']");
  const connChip       = container.querySelector("[data-role='connection-chip']");
  const suggestionsRow = container.querySelector("[data-role='suggestions']");

  suggestionsRow.innerHTML = SUGGESTIONS.map((s) =>
    `<button type="button" class="suggestion-button" data-suggestion="${s}">${s}</button>`
  ).join("");

  suggestionsRow.querySelectorAll("[data-suggestion]").forEach((btn) => {
    btn.addEventListener("click", () => { input.value = btn.dataset.suggestion ?? ""; input.focus(); });
  });

  const send = (mode = "ai") => {
    const text      = input.value.trim();
    const assetPath = assetPathInput.value.trim();
    if (!text) return;
    if (mode === "search")     callbacks.onCadSearch?.(text);
    else if (mode === "autopilot")  callbacks.onAutopilot?.(text);
    else if (mode === "multimodal") callbacks.onMultimodal?.(text, assetPath);
    else if (mode === "spatial")    callbacks.onSpatialEdit?.(text);
    else                            callbacks.onSend?.(text);
    input.value = "";
  };

  container.querySelector("[data-role='send']").addEventListener("click",      () => send("ai"));
  container.querySelector("[data-role='autopilot']").addEventListener("click", () => send("autopilot"));
  container.querySelector("[data-role='multimodal']").addEventListener("click",() => send("multimodal"));
  container.querySelector("[data-role='spatial']").addEventListener("click",   () => send("spatial"));
  container.querySelector("[data-role='search']").addEventListener("click",    () => send("search"));
  container.querySelector("[data-role='clear']").addEventListener("click",     () => callbacks.onClearFeed?.());

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send("ai"); }
  });

  return {
    focus() { input.focus(); },
    update(state) {
      const status = state.connection.ai;
      connChip.dataset.state = status;
      connChip.querySelector("span:last-child").textContent =
        status === "online" ? "AI Online" : status === "connecting" ? "Connecting" : status;

      if (state.feed.length === 0) {
        feed.innerHTML = `<div class="empty-state">AI messages, geometry events, and orchestration feedback stream here.</div>`;
        return;
      }
      feed.innerHTML = state.feed.slice(-18).map((item) => {
        const body = typeof item.payload === "string"
          ? item.payload
          : JSON.stringify(item.payload, null, 2);
        return `
          <article class="feed-item" data-kind="${item.kind}">
            <div class="feed-item-header">
              <span>${item.label}</span>
              <span>${item.time}</span>
            </div>
            ${body.includes("{") || body.includes("[")
              ? `<pre>${body}</pre>`
              : `<p>${body}</p>`}
          </article>
        `;
      }).join("");
      feed.scrollTop = feed.scrollHeight;
    }
  };
}
