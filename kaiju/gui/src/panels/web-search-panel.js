import { emptyState, escapeHtml, getReport, normalizeList, panelHeader, readField } from "./panel-kit.js";

export function createWebSearchPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Web Search", "Research Sector")}
    <div class="panel-control-row">
      <input name="query" placeholder="search engineering references..." />
      <button type="button" class="action-button" data-role="search">Search</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='search']").addEventListener("click", () => callbacks.onWebSearch?.({ query: readField(container, "query"), limit: 6 }));

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "webResult");
      const results = normalizeList(report, ["results", "items"]);
      body.innerHTML = results.length ? `
        <div class="panel-card-list">
          ${results.slice(0, 6).map((item) => `
            <article class="panel-entry-card">
              <strong>${escapeHtml(item.title || item.url || "Result")}</strong>
              <p>${escapeHtml(item.snippet || item.excerpt || item.content || "")}</p>
              <button type="button" class="ghost-button" data-read-url="${escapeHtml(item.url || "")}">Read page</button>
            </article>
          `).join("")}
        </div>
      ` : emptyState(report.content || report.text || "Search results and page reads will appear here.");

      body.querySelectorAll("[data-read-url]").forEach((button) => {
        button.addEventListener("click", () => callbacks.onWebRead?.({ url: button.dataset.readUrl }));
      });
    }
  };
}
