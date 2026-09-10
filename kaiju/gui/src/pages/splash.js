const DEFAULT_STEPS = [
  "Connecting to Geometry Server",
  "Starting Caspian AI Orchestrator",
  "Loading Context Graph",
  "Preparing Engineering Workspace",
];

export function createSplashScreen(container = document.body, options = {}) {
  const steps = options.steps || DEFAULT_STEPS;
  const root = document.createElement("div");
  root.className = "kaiju-splash";
  root.setAttribute("role", "status");
  root.setAttribute("aria-live", "polite");
  root.innerHTML = `
    <div class="splash-orbit" aria-hidden="true">
      <span></span><span></span><span></span>
    </div>
    <section class="splash-card">
      <div class="splash-logo-wrap">
        <img src="/assets/brand/kaiju-logo.png" alt="Kaiju logo">
      </div>
      <p class="splash-eyebrow">Large Computational Engineering Model</p>
      <h1>KAIJU</h1>
      <div class="splash-progress" aria-hidden="true"><span style="width:0%"></span></div>
      <ol class="splash-steps">
        ${steps.map((step, index) => `
          <li data-splash-step="${index}">
            <span></span>
            <strong>${step}</strong>
            <em>Queued</em>
          </li>
        `).join("")}
      </ol>
    </section>
  `;

  container.appendChild(root);
  const progress = root.querySelector(".splash-progress span");

  function update(index = 0, label = "") {
    const safeIndex = Math.max(0, Math.min(index, steps.length - 1));
    const pct = Math.round(((safeIndex + 1) / steps.length) * 100);
    if (progress) progress.style.width = `${pct}%`;
    root.querySelectorAll("[data-splash-step]").forEach((item, itemIndex) => {
      const state = itemIndex < safeIndex ? "done" : itemIndex === safeIndex ? "active" : "queued";
      item.dataset.state = state;
      item.querySelector("em").textContent = state === "done" ? "Ready" : state === "active" ? (label || "Loading") : "Queued";
    });
  }

  function complete() {
    update(steps.length - 1, "Ready");
    root.dataset.done = "true";
    window.setTimeout(() => root.remove(), options.exitDelayMs ?? 420);
  }

  update(0, "Loading");
  return { element: root, update, complete, destroy: () => root.remove() };
}
