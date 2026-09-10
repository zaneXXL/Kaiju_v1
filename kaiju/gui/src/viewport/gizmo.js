const VIEW_BUTTONS = [
  { row: 0, col: 1, label: "+Y", axis: "y", vector: { x: 0.18, y: 1, z: 0.12 } },
  { row: 1, col: 0, label: "-X", axis: "x", vector: { x: -1, y: 0.22, z: 0.08 } },
  { row: 1, col: 1, label: "ISO", axis: "z", vector: { x: 1, y: 0.85, z: 1 } },
  { row: 1, col: 2, label: "+X", axis: "x", vector: { x: 1, y: 0.22, z: 0.08 } },
  { row: 2, col: 1, label: "+Z", axis: "z", vector: { x: 0.15, y: 0.26, z: 1 } }
];

export const GIZMO_SNAP_PRESETS = {
  gridMm: [0.5, 1, 2.5, 5, 10, 25],
  anglesDeg: [15, 30, 45, 90]
};

export function snapToGrid(value, spacing = 1) {
  const safeSpacing = Math.max(Number(spacing) || 1, 1e-9);
  return Math.round(Number(value || 0) / safeSpacing) * safeSpacing;
}

export function snapAngleDegrees(value, preset = 15) {
  const safePreset = GIZMO_SNAP_PRESETS.anglesDeg.includes(Number(preset)) ? Number(preset) : 15;
  return Math.round(Number(value || 0) / safePreset) * safePreset;
}

export function modifierStateFromEvent(event = {}) {
  return {
    constrainAxis: !!event.shiftKey,
    snap: !!event.ctrlKey || !!event.metaKey,
    copy: !!event.altKey,
  };
}

export function createViewGizmo(container, options) {
  const root = document.createElement("div");
  root.className = "viewport-gizmo";

  VIEW_BUTTONS.forEach((view) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "gizmo-button";
    button.dataset.axis = view.axis;
    button.textContent = view.label;
    button.style.gridRow = String(view.row + 1);
    button.style.gridColumn = String(view.col + 1);
    button.addEventListener("click", () => options.onAlign?.(view.vector));
    root.appendChild(button);
  });

  container.appendChild(root);
  return {
    element: root,
    destroy() {
      root.remove();
    }
  };
}

export function createManipulatorHud(container, options = {}) {
  const root = document.createElement("div");
  root.className = "manipulator-hud";
  root.innerHTML = `
    <strong data-role="mode">${options.mode || "SELECT"}</strong>
    <span data-role="value">Ready</span>
    <small>Shift axis · Ctrl snap · Alt copy</small>
  `;
  container.appendChild(root);
  return {
    setMode(mode) {
      root.querySelector("[data-role='mode']").textContent = String(mode || "select").toUpperCase();
    },
    setValue(value) {
      root.querySelector("[data-role='value']").textContent = String(value || "Ready");
    },
    setVisible(visible) {
      root.hidden = !visible;
    },
    destroy() {
      root.remove();
    }
  };
}

export function createMeasurementRulerGizmo(container, options = {}) {
  const ruler = document.createElement("div");
  ruler.className = "measurement-ruler-gizmo";
  ruler.innerHTML = `<span></span><strong>${options.label || "0.00 mm"}</strong>`;
  container.appendChild(ruler);
  return {
    setMeasurement(label, widthPct = 38) {
      ruler.querySelector("strong").textContent = label;
      ruler.querySelector("span").style.width = `${Math.max(6, Math.min(100, widthPct))}%`;
    },
    destroy() {
      ruler.remove();
    }
  };
}

export function createAngularMeasurementArc(container, options = {}) {
  const arc = document.createElement("div");
  arc.className = "angular-measurement-arc";
  arc.innerHTML = `<i></i><strong>${options.label || "0 deg"}</strong>`;
  container.appendChild(arc);
  return {
    setAngle(degrees) {
      const clamped = Math.max(0, Math.min(360, Number(degrees) || 0));
      arc.style.setProperty("--angle", `${clamped}deg`);
      arc.querySelector("strong").textContent = `${clamped.toFixed(1)} deg`;
    },
    destroy() {
      arc.remove();
    }
  };
}
