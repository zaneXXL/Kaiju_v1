import { escapeHtml, getReport, imageSource, panelHeader, readField, resultSummary } from "./panel-kit.js";

export function createImageGenPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Image Generation", "Concept Sector")}
    <textarea name="prompt" class="panel-textarea" placeholder="Concept render prompt...">blueprint render of a ribbed aerospace bracket on a dark CAD grid</textarea>
    <div class="panel-control-row">
      <select name="style"><option>technical render</option><option>whitepaper diagram</option><option>manufacturing preview</option></select>
      <button type="button" class="action-button" data-role="generate">Generate</button>
      <button type="button" class="ghost-button" data-role="save">Save</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='generate']").addEventListener("click", () => callbacks.onGenerateImage?.({ prompt: readField(container, "prompt"), style: readField(container, "style") }));
  container.querySelector("[data-role='save']").addEventListener("click", () => callbacks.onSaveImage?.());

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "imageResult");
      const src = imageSource(report);
      body.innerHTML = `
        <div class="panel-panel-stack">
          <p class="panel-summary">${resultSummary(report, "Generated previews will appear here.")}</p>
          <div class="panel-image-preview">
            ${src ? `<img alt="generated concept" src="${src}" />` : `<span>${escapeHtml(readField(container, "style", "technical render"))}</span>`}
          </div>
        </div>
      `;
    }
  };
}
