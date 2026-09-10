import { emptyState, escapeHtml, getReport, normalizeList, panelHeader, readField } from "./panel-kit.js";

export function createCheckpointPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Design Versions", "Checkpoint Sector")}
    <div class="panel-control-row">
      <input name="label" placeholder="checkpoint label" value="GUI checkpoint" />
      <label><input name="autosave" type="checkbox" checked /> Auto-save</label>
      <button type="button" class="ghost-button" data-role="list">List</button>
      <button type="button" class="action-button" data-role="save">Save</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='save']").addEventListener("click", () => callbacks.onCheckpointSave?.({ label: readField(container, "label") }));
  container.querySelector("[data-role='list']").addEventListener("click", () => callbacks.onCheckpointList?.());

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "checkpointResult");
      const checkpoints = normalizeList(report, ["checkpoints", "items"]);
      body.innerHTML = checkpoints.length ? `
        <div class="panel-timeline">
          ${checkpoints.slice(0, 8).map((item) => `
            <article>
              <span>${escapeHtml(item.created_at || item.time || "")}</span>
              <strong>${escapeHtml(item.label || item.id)}</strong>
              <p>${escapeHtml((item.files || []).join(", ") || item.summary || "Snapshot")}</p>
              <button type="button" class="mini-button" data-restore="${escapeHtml(item.id || "")}">Restore</button>
            </article>
          `).join("")}
        </div>
      ` : emptyState("No checkpoints loaded yet. Save or list versions to populate the timeline.");

      body.querySelectorAll("[data-restore]").forEach((button) => {
        button.addEventListener("click", () => callbacks.onCheckpointRestore?.({ checkpointId: button.dataset.restore }));
      });
    }
  };
}
