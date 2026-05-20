const VIEW_BUTTONS = [
  { row: 0, col: 1, label: "+Y", axis: "y", vector: { x: 0.18, y: 1, z: 0.12 } },
  { row: 1, col: 0, label: "-X", axis: "x", vector: { x: -1, y: 0.22, z: 0.08 } },
  { row: 1, col: 1, label: "ISO", axis: "z", vector: { x: 1, y: 0.85, z: 1 } },
  { row: 1, col: 2, label: "+X", axis: "x", vector: { x: 1, y: 0.22, z: 0.08 } },
  { row: 2, col: 1, label: "+Z", axis: "z", vector: { x: 0.15, y: 0.26, z: 1 } }
];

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
