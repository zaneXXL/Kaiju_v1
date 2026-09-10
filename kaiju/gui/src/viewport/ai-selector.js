function clamp01(value) {
  return Math.max(0, Math.min(1, Number(value) || 0));
}

export class AISelector extends EventTarget {
  constructor(container, options = {}) {
    super();
    this.container = container;
    this.options = options;
    this.active = false;
    this.selectedObjectId = "";
    this.lastSelection = null;

    this.cursor = document.createElement("div");
    this.cursor.className = "ai-selector-cursor";
    this.cursor.hidden = true;
    this.container.appendChild(this.cursor);

    this.command = document.createElement("form");
    this.command.className = "ai-selector-command";
    this.command.hidden = true;
    this.command.innerHTML = `
      <span>AI Click Command</span>
      <input type="text" placeholder="Add a rib here, hollow this zone, reinforce this face...">
      <button type="submit">Run</button>
    `;
    this.container.appendChild(this.command);

    this._onPointerMove = (event) => this._pointerMove(event);
    this._onPointerDown = (event) => this._pointerDown(event);
    this._onSubmit = (event) => this._submit(event);
    this.container.addEventListener("pointermove", this._onPointerMove);
    this.container.addEventListener("pointerdown", this._onPointerDown);
    this.command.addEventListener("submit", this._onSubmit);
  }

  setSelectedObject(objectId) {
    this.selectedObjectId = objectId || "";
  }

  activate() {
    this.active = true;
    this.cursor.hidden = false;
    this.container.classList.add("ai-selector-active");
    this.dispatchEvent(new CustomEvent("statechange", { detail: { active: true } }));
  }

  deactivate() {
    this.active = false;
    this.cursor.hidden = true;
    this.command.hidden = true;
    this.container.classList.remove("ai-selector-active");
    this.dispatchEvent(new CustomEvent("statechange", { detail: { active: false } }));
  }

  toggle() {
    if (this.active) this.deactivate();
    else this.activate();
    return this.active;
  }

  dispose() {
    this.container.removeEventListener("pointermove", this._onPointerMove);
    this.container.removeEventListener("pointerdown", this._onPointerDown);
    this.command.removeEventListener("submit", this._onSubmit);
    this.cursor.remove();
    this.command.remove();
  }

  _relativePoint(event) {
    const rect = this.container.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    return {
      screen: { x, y },
      normalized: {
        x: clamp01(x / Math.max(rect.width, 1)),
        y: clamp01(y / Math.max(rect.height, 1)),
      },
      rect,
    };
  }

  _pointerMove(event) {
    if (!this.active) return;
    const { screen } = this._relativePoint(event);
    this.cursor.style.transform = `translate(${screen.x - 16}px, ${screen.y - 16}px)`;
  }

  _pointerDown(event) {
    if (!this.active || this.command.contains(event.target)) return;
    if (event.button !== 0) return;
    const point = this._relativePoint(event);
    const worldPoint = this.options.screenToWorld?.(point.normalized) || {
      x: (point.normalized.x - 0.5) * 200,
      y: 0,
      z: (0.5 - point.normalized.y) * 200,
    };
    this.lastSelection = {
      objectId: this.selectedObjectId,
      point: worldPoint,
      normal: { x: 0, y: 0, z: 1 },
      screen: point.screen,
    };
    this.command.hidden = false;
    this.command.style.left = `${Math.min(point.screen.x + 18, point.rect.width - 320)}px`;
    this.command.style.top = `${Math.min(point.screen.y + 18, point.rect.height - 150)}px`;
    this.command.querySelector("input")?.focus();
    this.dispatchEvent(new CustomEvent("select", { detail: this.lastSelection }));
  }

  _submit(event) {
    event.preventDefault();
    const input = this.command.querySelector("input");
    const instruction = String(input?.value || "").trim();
    if (!instruction || !this.lastSelection) return;
    this.dispatchEvent(new CustomEvent("command", {
      detail: {
        instruction,
        selection: this.lastSelection,
      }
    }));
    input.value = "";
    this.deactivate();
  }
}
