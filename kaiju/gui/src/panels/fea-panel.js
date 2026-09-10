export function createFeaPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Stress & Strain</p>
        <h2>FEA Structural</h2>
      </div>
      <div class="panel-actions">
        <button type="button" class="ghost-button" data-role="run-fea">Run Static</button>
        <button type="button" class="ghost-button" data-role="run-modal">Modal</button>
        <button type="button" class="ghost-button" data-role="run-fatigue">Fatigue</button>
      </div>
    </div>
    <div data-role="body" style="display:flex; flex-direction:column; gap:16px;"></div>
  `;

  const body = container.querySelector("[data-role='body']");
  const runButton = container.querySelector("[data-role='run-fea']");
  const modalButton = container.querySelector("[data-role='run-modal']");
  const fatigueButton = container.querySelector("[data-role='run-fatigue']");
  let dialCanvas = null;

  function numberOr(value, fallback = 0) {
    const number = Number(value);
    return Number.isFinite(number) ? number : fallback;
  }

  function drawSafetyFactorDial(canvas, factor = 2.45) {
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.parentElement.clientWidth;
    canvas.width = w * dpr;
    canvas.height = 130 * dpr;
    canvas.style.height = "130px";
    canvas.style.width = "100%";
    ctx.scale(dpr, dpr);

    const cx = w / 2;
    const cy = 110;
    const r = 70;

    // Draw dial track
    ctx.beginPath();
    ctx.arc(cx, cy, r, Math.PI, 2 * Math.PI, false);
    ctx.lineWidth = 14;
    ctx.strokeStyle = "rgba(255, 255, 255, 0.05)";
    ctx.stroke();

    // Draw color sweep sectors
    // Red (0 to 1.5)
    ctx.beginPath();
    ctx.arc(cx, cy, r, Math.PI, Math.PI + (Math.PI * 0.3), false);
    ctx.lineWidth = 14;
    ctx.strokeStyle = "rgba(255, 0, 79, 0.4)";
    ctx.stroke();

    // Yellow (1.5 to 3.0)
    ctx.beginPath();
    ctx.arc(cx, cy, r, Math.PI + (Math.PI * 0.3), Math.PI + (Math.PI * 0.6), false);
    ctx.strokeStyle = "rgba(255, 188, 0, 0.4)";
    ctx.stroke();

    // Green (3.0 to 5.0)
    ctx.beginPath();
    ctx.arc(cx, cy, r, Math.PI + (Math.PI * 0.6), 2 * Math.PI, false);
    ctx.strokeStyle = "rgba(0, 242, 254, 0.4)";
    ctx.stroke();

    // Draw active needle sweep
    const clampedFactor = Math.max(1.0, Math.min(factor, 5.0));
    const angle = Math.PI + (Math.PI * ((clampedFactor - 1.0) / 4.0));
    
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + (r - 10) * Math.cos(angle), cy + (r - 10) * Math.sin(angle));
    ctx.lineWidth = 4;
    ctx.strokeStyle = "#4f94ff";
    ctx.stroke();

    // Needle pivot circle
    ctx.beginPath();
    ctx.arc(cx, cy, 8, 0, 2 * Math.PI);
    ctx.fillStyle = "#ffffff";
    ctx.fill();

    // Text label
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 20px Inter, Arial";
    ctx.textAlign = "center";
    ctx.fillText(factor.toFixed(2), cx, cy - 20);

    ctx.fillStyle = "#8ba4bd";
    ctx.font = "10px monospace";
    ctx.fillText("SAFETY FACTOR", cx, cy - 4);
  }

  runButton.addEventListener("click", () => {
    const fixedFaceSelect = body.querySelector("select");
    const loadForceInput = body.querySelector("input[type='number']");
    const fixedFace = fixedFaceSelect ? fixedFaceSelect.value : "Bottom Face";
    const loadForce = loadForceInput ? parseFloat(loadForceInput.value) : 15000;
    
    callbacks.onRunFea?.({ fixedFace, loadForce });
  });
  modalButton?.addEventListener("click", () => callbacks.onRunModal?.({ num_modes: 8, excitation_hz: 120 }));
  fatigueButton?.addEventListener("click", () => callbacks.onRunFatigue?.({ stress_amplitude_mpa: 80, requested_cycles: 1000000 }));

  return {
    update(state) {
      const selected = state.selectedId ? state.objects[state.selectedId] : null;
      if (!selected) {
        body.innerHTML = `<div class="empty-state">Select a shape to initialize Finite Element Analysis (FEA) solver.</div>`;
        dialCanvas = null;
        runButton.disabled = true;
        if (modalButton) modalButton.disabled = true;
        if (fatigueButton) fatigueButton.disabled = true;
        return;
      }
      runButton.disabled = false;
      if (modalButton) modalButton.disabled = false;
      if (fatigueButton) fatigueButton.disabled = false;

      const progress = state.reports?.simProgress || {};
      const isSolving = String(progress.solver || progress.type || "").toLowerCase().includes("fea")
        || String(progress.stage || "").toLowerCase().includes("calculix");
      const fea = {
        max_von_mises_mpa: 142.5,
        max_displacement_mm: 0.0452,
        yield_strength_mpa: 245.0,
        safety_factor: 2.45,
        utilization_pct: 58.0,
        mesh_node_count: 12480,
        mesh_element_count: 64205,
        mesh_min_quality: 0.18,
        mesh_mean_quality: 1.08,
        summary: "Mock Static Analysis complete. Safety factor: 2.45 (Aluminium)."
      ,
        ...(selected.feaResult?.result || selected.feaResult || {})
      };

      const isMock = !selected.feaResult;
      const utilizationPct = numberOr(fea.utilization_pct, numberOr(fea.max_von_mises_mpa) / Math.max(numberOr(fea.yield_strength_mpa, 1), 1) * 100);

      body.innerHTML = `
        <div class="fea-grid" style="display:flex; flex-direction:column; gap:12px;">
          <!-- Model identification -->
          <div class="badge-row">
            <span class="badge" style="background: rgba(255, 0, 127, 0.1); border: 1px solid rgba(255, 0, 127, 0.2); color: #ff007f;">${selected.label || selected.objectId}</span>
            <span class="badge">${isMock ? "FEA Prototype" : "FEA Solved"}</span>
            ${isSolving ? `<span class="badge" data-tone="warning">CalculiX running</span>` : ""}
          </div>

          <div class="analysis-card" style="padding: 10px; display:flex; flex-direction:column; gap:8px;">
            <h4 style="margin:0; font-size:11px; text-transform:uppercase; color:#8ba4bd;">Viewport Overlay</h4>
            <div class="badge-row">
              <button type="button" class="ghost-button" data-fea-overlay="stress">Stress Map</button>
              <button type="button" class="ghost-button" data-fea-overlay="displacement">Displacement</button>
              <button type="button" class="ghost-button" data-fea-overlay="safety">Safety Factor</button>
              <button type="button" class="ghost-button" data-fea-overlay="deformed">Deformed Shape</button>
              <button type="button" class="ghost-button" data-fea-overlay="clear">Clear</button>
            </div>
          </div>

          <!-- Dial Canvas -->
          <div class="analysis-card" style="padding: 4px;">
            <canvas id="fea-dial-canvas" style="display: block;"></canvas>
          </div>

          <!-- Boundary Condition Inputs -->
          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 8px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Boundary Constraints</h4>
            <div style="display: flex; flex-direction: column; gap: 8px;">
              <div style="display: flex; gap: 8px; justify-content: space-between; align-items: center;">
                <span style="font-size: 10px; color: #8ba4bd;">Fixed Constraint</span>
                <select style="background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 2px 6px; border-radius: 4px; font-size: 10px;">
                  <option>Bottom Face</option>
                  <option>Inlet Ring</option>
                  <option>Mounting Holes</option>
                </select>
              </div>
              <div style="display: flex; gap: 8px; justify-content: space-between; align-items: center;">
                <span style="font-size: 10px; color: #8ba4bd;">Load Force (N)</span>
                <input type="number" value="15000" style="background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 2px 6px; border-radius: 4px; font-size: 10px; width: 80px; font-family: monospace;" />
              </div>
            </div>
          </div>

          <!-- Stress Gradient & Utilization -->
          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 8px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Stress Distribution (Von Mises)</h4>
            <div>
              <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd; margin-bottom: 2px;">
                <span>Peak Stress</span><span>${numberOr(fea.max_von_mises_mpa).toFixed(1)} MPa</span>
              </div>
              <div style="height: 6px; background: rgba(255, 255, 255, 0.05); border-radius: 3px; overflow: hidden;">
                <div style="height: 100%; width: ${Math.min(100, utilizationPct)}%; background: linear-gradient(90deg, #00f2fe, #ffbc00, #ff007f); border-radius: 3px;"></div>
              </div>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 9px; color: #8ba4bd;">
              <span>Yield: ${numberOr(fea.yield_strength_mpa).toFixed(1)} MPa</span>
              <span style="color: ${utilizationPct < 100 ? "#00f2fe" : "#ff004f"}; font-weight: bold;">
                ${utilizationPct < 100 ? `Safe (${utilizationPct.toFixed(0)}% Yield)` : `Overstressed (${utilizationPct.toFixed(0)}% Yield)`}
              </span>
            </div>
          </div>

          <!-- Mesh Quality Metrics & Displacement -->
          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 8px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Mesh & Deformation</h4>
            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 10px;">
              <div style="display: flex; justify-content: space-between; border-bottom: 1px solid rgba(255,255,255,0.05); padding-bottom: 4px;">
                <span style="color: #8ba4bd;">Nodes</span><strong style="font-family: monospace;">${numberOr(fea.mesh_node_count, 0)}</strong>
              </div>
              <div style="display: flex; justify-content: space-between; border-bottom: 1px solid rgba(255,255,255,0.05); padding-bottom: 4px;">
                <span style="color: #8ba4bd;">Elements</span><strong style="font-family: monospace;">${numberOr(fea.mesh_element_count, 0)}</strong>
              </div>
              <div style="display: flex; justify-content: space-between;">
                <span style="color: #8ba4bd;">Max Displacement</span><strong style="font-family: monospace;">${numberOr(fea.max_displacement_mm).toFixed(4)} mm</strong>
              </div>
              <div style="display: flex; justify-content: space-between;">
                <span style="color: #8ba4bd;">Aspect Ratio (Avg)</span><strong style="font-family: monospace;">${numberOr(fea.mesh_mean_quality).toFixed(2)}</strong>
              </div>
            </div>
          </div>

          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 8px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Transient Playback</h4>
            <div style="display:flex; justify-content:space-between; font-size:10px; color:#8ba4bd;">
              <span>Time step</span><span id="fea-time-step">0.025 s</span>
            </div>
            <input id="fea-time-slider" type="range" min="0" max="100" value="25" style="accent-color:#4f94ff;" />
            <div style="display:flex; justify-content:space-between; font-size:10px;">
              <button type="button" class="ghost-button" id="fea-playback">Play Dynamic</button>
              <span style="color:${fea.safety_factor > 2 ? "#00f2fe" : "#ffbc00"};">Fatigue: ${fea.safety_factor > 2 ? "low" : "review"}</span>
            </div>
          </div>
        </div>
      `;

      dialCanvas = document.getElementById("fea-dial-canvas");
      drawSafetyFactorDial(dialCanvas, numberOr(fea.safety_factor, 1.0));
      body.querySelectorAll("[data-fea-overlay]").forEach((button) => {
        button.addEventListener("click", () => callbacks.onOverlayChange?.({
          solver: "fea",
          overlay: button.dataset.feaOverlay,
          shapeId: selected.objectId,
          result: fea,
        }));
      });
      body.querySelector("#fea-time-slider")?.addEventListener("input", (event) => {
        body.querySelector("#fea-time-step").textContent = `${(Number(event.target.value) / 1000).toFixed(3)} s`;
        callbacks.onTransientFrame?.(Number(event.target.value));
      });
      body.querySelector("#fea-playback")?.addEventListener("click", () => callbacks.onTransientPlayback?.());
    }
  };
}
