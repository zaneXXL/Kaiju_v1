import { escapeHtml, formatNumber, getReport, metricGrid, panelHeader, readField, resultSummary, sparkBars } from "./panel-kit.js";

export function createAssemblyPanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Kinematic Assembly", "Joint Sector")}
    <div class="panel-control-row">
      <label>Base angle <input name="angle" type="range" min="-90" max="90" value="25" /></label>
      <label>Link A <input name="linkA" type="number" value="80" /></label>
      <label>Link B <input name="linkB" type="number" value="65" /></label>
      <button type="button" class="action-button" data-role="solve">Solve</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='solve']").addEventListener("click", () => {
    callbacks.onSolveKinematics?.({
      joints: [
        { id: "base", type: "revolute", angle_deg: readField(container, "angle", 25), length_mm: readField(container, "linkA", 80) },
        { id: "elbow", type: "revolute", angle_deg: 42, length_mm: readField(container, "linkB", 65) },
      ],
      linkLengthsMm: [readField(container, "linkA", 80), readField(container, "linkB", 65)],
    });
  });

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "kinematicsResult");
      const joints = Array.isArray(report.joints) ? report.joints : [
        { id: "base", angle_deg: readField(container, "angle", 25), torque_nm: 12.4 },
        { id: "elbow", angle_deg: 42, torque_nm: 8.7 },
      ];
      body.innerHTML = `
        <div class="panel-panel-stack">
          <p class="panel-summary">${resultSummary(report, "Forward and inverse kinematics readouts will appear here.")}</p>
          ${metricGrid([
            { label: "Joints", value: String(joints.length) },
            { label: "End X", value: formatNumber(report.end_effector?.x ?? report.position?.x, 1) },
            { label: "End Y", value: formatNumber(report.end_effector?.y ?? report.position?.y, 1) },
          ])}
          <section class="analysis-card">
            <h4>Torque Readout</h4>
            ${sparkBars(joints.map((joint) => joint.torque_nm ?? Math.abs(joint.angle_deg ?? 0) / 3), { labels: joints.map((joint) => joint.id || joint.type || "joint") })}
          </section>
          <div class="panel-card-list">
            ${joints.map((joint) => `
              <article class="panel-entry-card">
                <strong>${escapeHtml(joint.id || joint.type || "joint")}</strong>
                <p>Angle ${formatNumber(joint.angle_deg, 1)} deg - Torque ${formatNumber(joint.torque_nm, 2)} Nm</p>
              </article>
            `).join("")}
          </div>
        </div>
      `;
    }
  };
}
