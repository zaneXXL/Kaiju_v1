export function normalizeFrontendError(message) {
  if (!message) return "Kaiju hit a runtime issue.";
  if (typeof message === "string") return message;
  return message.message || message.payload || message.error || "Kaiju hit a runtime issue.";
}

export function showProductionToast({ kind = "system", title = "Kaiju", message = "", timeoutMs = 5200 } = {}) {
  const root = document.body;
  if (!root) return;
  let stack = document.querySelector("[data-role='kaiju-toast-stack']");
  if (!stack) {
    stack = document.createElement("div");
    stack.className = "kaiju-toast-stack";
    stack.dataset.role = "kaiju-toast-stack";
    root.appendChild(stack);
  }
  const toast = document.createElement("article");
  toast.className = `kaiju-toast kaiju-toast-${kind}`;
  toast.innerHTML = `
    <strong>${escapeToast(title)}</strong>
    <span>${escapeToast(normalizeFrontendError(message))}</span>
  `;
  stack.appendChild(toast);
  window.setTimeout(() => {
    toast.classList.add("is-leaving");
    window.setTimeout(() => toast.remove(), 240);
  }, Math.max(1200, timeoutMs));
}

export function installProductionGuards({ onReport } = {}) {
  window.addEventListener("error", (event) => {
    onReport?.({ type: "browser_error", message: event.message, source: event.filename, line: event.lineno });
    showProductionToast({ kind: "error", title: "Runtime Error", message: event.message });
  });
  window.addEventListener("unhandledrejection", (event) => {
    const reason = normalizeFrontendError(event.reason);
    onReport?.({ type: "promise_rejection", message: reason });
    showProductionToast({ kind: "error", title: "Async Error", message: reason });
  });
  if ("PerformanceObserver" in window) {
    try {
      const observer = new PerformanceObserver((list) => {
        list.getEntries().forEach((entry) => {
          if (entry.duration > 120) {
            onReport?.({ type: "long_task", duration_ms: Math.round(entry.duration), name: entry.name || "task" });
          }
        });
      });
      observer.observe({ entryTypes: ["longtask"] });
    } catch {
      // PerformanceObserver support varies by browser; absence should not affect CAD.
    }
  }
}

function escapeToast(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  })[char]);
}
