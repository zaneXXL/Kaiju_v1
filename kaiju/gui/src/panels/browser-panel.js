import { escapeHtml, getReport, imageSource, panelHeader, readField, resultSummary } from "./panel-kit.js";

export function createBrowserPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Browser Harness", "Web Interaction Sector")}
    <div class="panel-control-row">
      <input name="url" placeholder="https://example.com" value="https://example.com" />
      <button type="button" class="ghost-button" data-role="navigate">Go</button>
      <button type="button" class="ghost-button" data-role="scrape">Scrape</button>
      <button type="button" class="action-button" data-role="shot">Screenshot</button>
    </div>
    <div data-role="body"></div>
  `;

  const payload = () => ({ url: readField(container, "url") });
  container.querySelector("[data-role='navigate']").addEventListener("click", () => callbacks.onBrowserNavigate?.(payload()));
  container.querySelector("[data-role='scrape']").addEventListener("click", () => callbacks.onBrowserScrape?.(payload()));
  container.querySelector("[data-role='shot']").addEventListener("click", () => callbacks.onBrowserScreenshot?.(payload()));

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "browserResult");
      const src = imageSource(report);
      body.innerHTML = `
        <div class="panel-panel-stack">
          <p class="panel-summary">${resultSummary(report, "Navigate, scrape, or capture browser pages from here.")}</p>
          <div class="panel-browser-preview">
            ${src ? `<img alt="browser screenshot" src="${src}" />` : `<span>${escapeHtml(report.url || "No screenshot yet")}</span>`}
          </div>
          <article class="analysis-card">
            <h4>${escapeHtml(report.title || "Scrape Results")}</h4>
            <p>${escapeHtml(report.text || report.content || report.excerpt || "Page content and extraction output will render here.")}</p>
          </article>
        </div>
      `;
    }
  };
}
