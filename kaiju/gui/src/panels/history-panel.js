export function createHistoryPanel(container, callbacks = {}) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Parametric Timeline</p>
        <h2>Design History</h2>
      </div>
      <button type="button" class="ghost-button" data-role="checkpoint">Checkpoint</button>
    </div>
    <div data-role="history-body" class="analysis-card"></div>
  `;
  container.querySelector("[data-role='checkpoint']")?.addEventListener("click", () => callbacks.onCheckpoint?.());
  const body = container.querySelector("[data-role='history-body']");
  return {
    update(state = {}) {
      const steps = state.historySteps || state.reports?.history?.steps || [];
      body.innerHTML = steps.length
        ? steps.map((step, index) => `<button type="button" class="ghost-button" data-index="${index}">${index + 1}. ${step.commandType || step.type || "operation"}</button>`).join("")
        : `<div class="empty-state">No parametric steps yet.</div>`;
      body.querySelectorAll("[data-index]").forEach((button) => {
        button.addEventListener("click", () => callbacks.onRewind?.(Number(button.dataset.index)));
      });
    }
  };
}
