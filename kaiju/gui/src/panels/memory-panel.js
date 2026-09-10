import { emptyState, escapeHtml, getReport, normalizeList, panelHeader, readField } from "./panel-kit.js";

export function createMemoryPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("AI Memory", "Memory Browser")}
    <div class="panel-control-row">
      <input name="query" placeholder="Search memory..." />
      <button type="button" class="ghost-button" data-role="recall">Recall</button>
      <button type="button" class="ghost-button" data-role="list">List</button>
    </div>
    <textarea name="content" class="panel-textarea" placeholder="Store a design note, decision, or material insight..."></textarea>
    <div class="panel-control-row">
      <input name="tags" placeholder="tags: bracket, fea, pla" />
      <button type="button" class="action-button" data-role="store">Add Memory</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='store']").addEventListener("click", () => callbacks.onMemoryStore?.({ content: readField(container, "content"), tags: readField(container, "tags") }));
  container.querySelector("[data-role='recall']").addEventListener("click", () => callbacks.onMemoryRecall?.({ query: readField(container, "query"), limit: 16 }));
  container.querySelector("[data-role='list']").addEventListener("click", () => callbacks.onMemoryList?.({ limit: 24 }));

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "memoryResult");
      const items = normalizeList(report, ["items", "memories", "results"]);
      body.innerHTML = items.length ? `
        <div class="panel-card-list">
          ${items.slice(0, 10).map((item) => `
            <article class="panel-entry-card">
              <strong>${escapeHtml(item.title || item.content?.slice?.(0, 42) || item.id || "Memory")}</strong>
              <p>${escapeHtml(item.content || item.text || item.summary || "")}</p>
              <div class="badge-row">
                ${(item.tags || []).map((tag) => `<span class="badge">${escapeHtml(tag)}</span>`).join("")}
                <button type="button" class="mini-button" data-delete-memory="${escapeHtml(item.id || "")}">Delete</button>
              </div>
            </article>
          `).join("")}
        </div>
      ` : emptyState("No memory entries loaded yet. Store a note or list memory to populate this browser.");

      body.querySelectorAll("[data-delete-memory]").forEach((button) => {
        button.addEventListener("click", () => callbacks.onMemoryDelete?.({ id: button.dataset.deleteMemory }));
      });
    }
  };
}
