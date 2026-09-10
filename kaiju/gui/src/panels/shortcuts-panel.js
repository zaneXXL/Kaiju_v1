import { escapeHtml } from "./settings/shared.js";

const SHORTCUT_GROUPS = [
  {
    title: "Navigation",
    shortcuts: [
      ["?", "Open this overlay"],
      ["F", "Fillet mode"],
      ["1 / 2 / 3", "Snap camera to side, top, or front"],
      ["Shift + T", "Toggle theme"],
      ["Shift + G", "Toggle viewport grid"],
    ],
  },
  {
    title: "Selection & Manipulators",
    shortcuts: [
      ["G", "Translate gizmo"],
      ["R", "Rotate gizmo"],
      ["S", "Scale gizmo"],
      ["E", "Extrude selected face"],
      ["D", "Dimension edit"],
      ["X", "Section plane"],
      ["M", "Measure selected body"],
    ],
  },
  {
    title: "Command Flow",
    shortcuts: [
      ["Ctrl + J", "Focus Caspian message bar"],
      ["Ctrl + E", "Open export page"],
      ["Ctrl + Shift + M", "Open AI sectors"],
      ["Ctrl + Z / Y", "Undo or redo viewport edits"],
    ],
  },
];

export function createShortcutsPanel(container = document.body, options = {}) {
  const root = document.createElement("aside");
  root.className = "shortcuts-overlay";
  root.setAttribute("aria-hidden", "true");
  root.innerHTML = `
    <div class="shortcuts-scrim" data-shortcuts-close></div>
    <section class="shortcuts-dialog" role="dialog" aria-modal="true" aria-label="Kaiju keyboard shortcuts">
      <header>
        <div>
          <p class="panel-eyebrow">Command Surface</p>
          <h2>Shortcuts & Help</h2>
        </div>
        <button type="button" class="icon-button" data-shortcuts-close aria-label="Close shortcuts">&times;</button>
      </header>
      <label class="shortcuts-search">
        <span>Search shortcuts</span>
        <input type="search" placeholder="navigation, measure, export..." data-shortcuts-search>
      </label>
      <div class="shortcuts-grid" data-shortcuts-grid></div>
      <footer>
        <strong>KAIJU operator note</strong>
        <span>Use chat to reason with Caspian. Use Build only when you want geometry generated.</span>
      </footer>
    </section>
  `;

  container.appendChild(root);
  const grid = root.querySelector("[data-shortcuts-grid]");
  const input = root.querySelector("[data-shortcuts-search]");

  function render(query = "") {
    const needle = String(query || "").trim().toLowerCase();
    grid.innerHTML = SHORTCUT_GROUPS.map((group) => {
      const items = group.shortcuts.filter(([keys, label]) => {
        const haystack = `${group.title} ${keys} ${label}`.toLowerCase();
        return !needle || haystack.includes(needle);
      });
      if (!items.length) return "";
      return `
        <article class="shortcuts-card">
          <h3>${escapeHtml(group.title)}</h3>
          ${items.map(([keys, label]) => `
            <div class="shortcut-row">
              <kbd>${escapeHtml(keys)}</kbd>
              <span>${escapeHtml(label)}</span>
            </div>
          `).join("")}
        </article>
      `;
    }).join("") || `<article class="shortcuts-card"><h3>No match</h3><p>Try a broader command name.</p></article>`;
  }

  function open() {
    root.classList.add("open");
    root.setAttribute("aria-hidden", "false");
    render(input.value);
    window.setTimeout(() => input.focus(), 60);
    options.onOpen?.();
  }

  function close() {
    root.classList.remove("open");
    root.setAttribute("aria-hidden", "true");
    options.onClose?.();
  }

  function toggle() {
    if (root.classList.contains("open")) close();
    else open();
  }

  input.addEventListener("input", () => render(input.value));
  const onKeyDown = (event) => {
    if (event.key === "Escape" && root.classList.contains("open")) {
      event.preventDefault();
      close();
    }
  };
  window.addEventListener("keydown", onKeyDown);
  root.querySelectorAll("[data-shortcuts-close]").forEach((button) => {
    button.addEventListener("click", close);
  });

  render();
  return {
    element: root,
    open,
    close,
    toggle,
    destroy: () => {
      window.removeEventListener("keydown", onKeyDown);
      root.remove();
    },
  };
}
