import { emptyState, escapeHtml, getReport, normalizeList, panelHeader, progressBar, readField } from "./panel-kit.js";

export function createTodoPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Task Tracker", "Todo Sector")}
    <div class="panel-control-row">
      <input name="content" placeholder="Add engineering task..." />
      <select name="priority"><option>normal</option><option>high</option><option>low</option></select>
      <button type="button" class="ghost-button" data-role="list">List</button>
      <button type="button" class="action-button" data-role="add">Add</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='add']").addEventListener("click", () => callbacks.onTodoAdd?.({ content: readField(container, "content"), priority: readField(container, "priority", "normal") }));
  container.querySelector("[data-role='list']").addEventListener("click", () => callbacks.onTodoList?.());

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "todoResult");
      const todos = normalizeList(report, ["todos", "items"]);
      const done = todos.filter((item) => item.done || item.completed).length;
      body.innerHTML = todos.length ? `
        ${progressBar(done, todos.length, "Task progress")}
        <div class="panel-card-list">
          ${todos.slice(0, 10).map((todo) => `
            <label class="panel-todo-row">
              <input type="checkbox" ${todo.done || todo.completed ? "checked" : ""} data-todo-id="${escapeHtml(todo.id || "")}" />
              <span>${escapeHtml(todo.content || todo.title || todo.id)}</span>
              <em>${escapeHtml(todo.priority || "normal")}</em>
            </label>
          `).join("")}
        </div>
      ` : emptyState("No tasks loaded yet. Add or list todos to synchronize the tracker.");

      body.querySelectorAll("[data-todo-id]").forEach((input) => {
        input.addEventListener("change", () => callbacks.onTodoComplete?.({ todoId: input.dataset.todoId }));
      });
    }
  };
}
