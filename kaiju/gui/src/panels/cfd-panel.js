export function createCfdPanel(container, callbacks) {
  container.innerHTML = `
    <div class="panel-header">
      <div>
        <p class="panel-eyebrow">Aerodynamics</p>
        <h2>CFD Fluid Flow</h2>
      </div>
      <button type="button" class="ghost-button" data-role="run-cfd">Solve Flow</button>
    </div>
    <div data-role="body" style="display:flex; flex-direction:column; gap:16px;"></div>
  `;

  const body = container.querySelector("[data-role='body']");
  const runButton = container.querySelector("[data-role='run-cfd']");
  
  // Custom Navier-Stokes canvas graph state
  let cfdCanvas = null;
  let animationFrameId = null;
  let iterations = [];
  let dragCoefs = [];
  let liftCoefs = [];

  function numberOr(value, fallback = 0) {
    const number = Number(value);
    return Number.isFinite(number) ? number : fallback;
  }

  function initConvergencePlot(canvas) {
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    canvas.width = canvas.parentElement.clientWidth * dpr;
    canvas.height = 140 * dpr;
    canvas.style.height = "140px";
    canvas.style.width = "100%";
    ctx.scale(dpr, dpr);

    // Draw grid
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = "rgba(139, 164, 189, 0.1)";
    ctx.lineWidth = 1;
    
    // Draw 5 horizontal gridlines
    for (let i = 1; i < 5; i++) {
      const y = (140 / 5) * i;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(canvas.width / dpr, y);
      ctx.stroke();
    }

    // Generate Navier-Stokes mock residuals if empty
    if (iterations.length === 0) {
      for (let i = 1; i <= 60; i++) {
        iterations.push(i);
        // Residual decay curves
        dragCoefs.push(0.3 + 0.5 * Math.exp(-i / 15) + (Math.random() - 0.5) * 0.02 * Math.exp(-i / 30));
        liftCoefs.push(0.12 + 0.25 * Math.exp(-i / 12) + (Math.random() - 0.5) * 0.01 * Math.exp(-i / 30));
      }
    }

    // Plot residual curves
    const w = canvas.width / dpr;
    const h = 140;

    // Drag Residual Line (Cyan)
    ctx.strokeStyle = "#4f94ff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    iterations.forEach((iter, idx) => {
      const x = (w / iterations.length) * idx;
      const y = h - (dragCoefs[idx] * (h - 20));
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Lift Residual Line (Magenta)
    ctx.strokeStyle = "#ff007f";
    ctx.beginPath();
    iterations.forEach((iter, idx) => {
      const x = (w / iterations.length) * idx;
      const y = h - (liftCoefs[idx] * (h - 20) * 2.5);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Text details
    ctx.fillStyle = "#8ba4bd";
    ctx.font = "10px monospace";
    ctx.fillText("Steady Residuals Log10", 8, 16);
  }

  // Animation to simulate steady convergence refresh
  function animateResiduals() {
    if (!cfdCanvas) return;
    // Push new convergence step
    const nextIter = iterations.length + 1;
    iterations.push(nextIter);
    const lastDrag = dragCoefs[dragCoefs.length - 1] || 0.3;
    const lastLift = liftCoefs[liftCoefs.length - 1] || 0.12;
    
    // Decay slightly towards converged value
    dragCoefs.push(0.3 + (lastDrag - 0.3) * 0.98 + (Math.random() - 0.5) * 0.005);
    liftCoefs.push(0.12 + (lastLift - 0.12) * 0.97 + (Math.random() - 0.5) * 0.004);

    if (iterations.length > 80) {
      iterations.shift();
      dragCoefs.shift();
      liftCoefs.shift();
    }

    initConvergencePlot(cfdCanvas);
    animationFrameId = setTimeout(animateResiduals, 400);
  }

  runButton.addEventListener("click", () => {
    // Reset residual array and animate
    iterations = [];
    dragCoefs = [];
    liftCoefs = [];
    if (animationFrameId) clearTimeout(animationFrameId);
    animateResiduals();
    
    const velocityScaleInput = body.querySelector("input[min='5']");
    const velocityScale = velocityScaleInput ? parseFloat(velocityScaleInput.value) / 10 : 1.2;
    const baseVelocity = 25.0;
    const velocity = baseVelocity * velocityScale;
    
    callbacks.onSolve?.({ velocity });
  });

  return {
    update(state) {
      const selected = state.selectedId ? state.objects[state.selectedId] : null;
      if (!selected) {
        body.innerHTML = `<div class="empty-state">Select a shape to initialize Steady-State CFD Flow simulation.</div>`;
        cfdCanvas = null;
        if (animationFrameId) { clearTimeout(animationFrameId); animationFrameId = null; }
        runButton.disabled = true;
        return;
      }
      runButton.disabled = false;

      const progress = state.reports?.simProgress || {};
      const isSolving = String(progress.solver || progress.type || "").toLowerCase().includes("cfd")
        || String(progress.stage || "").toLowerCase().includes("su2");
      const cfd = {
        reynolds_number: 1480000,
        mach_number: 0.12,
        drag_coefficient: 0.312,
        lift_coefficient: 0.128,
        drag_force_n: 142.1,
        lift_force_n: 412.5,
        moment_nm: 12.8,
        velocity_ms: 30.0,
        mesh_node_count: 8520,
        mesh_element_count: 42100
      ,
        ...(selected.cfdResult?.result || selected.cfdResult || {})
      };

      const isMock = !selected.cfdResult;

      body.innerHTML = `
        <div class="cfd-grid" style="display:flex; flex-direction:column; gap:12px;">
          <!-- Active Model info -->
          <div class="badge-row">
            <span class="badge" style="background: rgba(79, 148, 255, 0.1); border: 1px solid rgba(79, 148, 255, 0.2); color: #4f94ff;">${selected.label || selected.objectId}</span>
            <span class="badge">${isMock ? "CFD Prototype" : "CFD Solved"}</span>
            ${isSolving ? `<span class="badge" data-tone="warning">SU2 running</span>` : ""}
          </div>

          <div class="analysis-card" style="padding: 10px; display:flex; flex-direction:column; gap:8px;">
            <h4 style="margin:0; font-size:11px; text-transform:uppercase; color:#8ba4bd;">Viewport Overlay</h4>
            <div class="badge-row">
              <button type="button" class="ghost-button" data-cfd-overlay="pressure">Pressure Map</button>
              <button type="button" class="ghost-button" data-cfd-overlay="velocity">Velocity Map</button>
              <button type="button" class="ghost-button" data-cfd-overlay="streamlines">Streamlines</button>
              <button type="button" class="ghost-button" data-cfd-overlay="particles">Particles</button>
              <button type="button" class="ghost-button" data-cfd-overlay="clear">Clear</button>
            </div>
          </div>

          <!-- Convergence Canvas Graph -->
          <div class="analysis-card" style="padding: 8px;">
            <h4 style="margin: 0 0 8px 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd; letter-spacing: 0.05em;">Navier-Stokes Steady Convergence</h4>
            <canvas id="cfd-residuals-canvas" style="display: block; background: rgba(12, 16, 26, 0.6); border-radius: 4px;"></canvas>
          </div>

          <!-- Speck Cards -->
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px;">
            <div class="analysis-card" style="padding: 10px; display: flex; flex-direction: column; gap: 4px;">
              <span style="font-size: 10px; color: #8ba4bd;">Reynolds Number</span>
              <strong style="font-family: monospace; font-size: 14px;">${numberOr(cfd.reynolds_number).toExponential(2)}</strong>
            </div>
            <div class="analysis-card" style="padding: 10px; display: flex; flex-direction: column; gap: 4px;">
              <span style="font-size: 10px; color: #8ba4bd;">Mach Number</span>
              <strong style="font-family: monospace; font-size: 14px;">${numberOr(cfd.mach_number).toFixed(3)}</strong>
            </div>
            <div class="analysis-card" style="padding: 10px; display: flex; flex-direction: column; gap: 4px;">
              <span style="font-size: 10px; color: #8ba4bd;">Drag Coeff (Cd)</span>
              <strong style="font-family: monospace; font-size: 14px; color: #4f94ff;">${numberOr(cfd.drag_coefficient).toFixed(4)}</strong>
            </div>
            <div class="analysis-card" style="padding: 10px; display: flex; flex-direction: column; gap: 4px;">
              <span style="font-size: 10px; color: #8ba4bd;">Lift Coeff (Cl)</span>
              <strong style="font-family: monospace; font-size: 14px; color: #ff007f;">${numberOr(cfd.lift_coefficient).toFixed(4)}</strong>
            </div>
          </div>

          <!-- CFD Force Bar Graphs -->
          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 8px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Steady Force Breakdown (N)</h4>
            <div style="display: flex; flex-direction: column; gap: 6px;">
              <div>
                <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd; margin-bottom: 2px;">
                  <span>Lift (Fz)</span><span>${numberOr(cfd.lift_force_n).toFixed(1)} N</span>
                </div>
                <div style="height: 6px; background: rgba(255, 255, 255, 0.05); border-radius: 3px; overflow: hidden;">
                  <div style="height: 100%; width: ${Math.min(100, Math.max(10, numberOr(cfd.lift_coefficient) * 500))}%; background: linear-gradient(90deg, #4f94ff, #ff007f); border-radius: 3px;"></div>
                </div>
              </div>
              <div>
                <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd; margin-bottom: 2px;">
                  <span>Drag (Fx)</span><span>${numberOr(cfd.drag_force_n).toFixed(1)} N</span>
                </div>
                <div style="height: 6px; background: rgba(255, 255, 255, 0.05); border-radius: 3px; overflow: hidden;">
                  <div style="height: 100%; width: ${Math.min(100, Math.max(10, numberOr(cfd.drag_coefficient) * 250))}%; background: linear-gradient(90deg, #4f94ff, #00f2fe); border-radius: 3px;"></div>
                </div>
              </div>
              <div>
                <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd; margin-bottom: 2px;">
                  <span>Moment (My)</span><span>${numberOr(cfd.moment_nm).toFixed(1)} N-m</span>
                </div>
                <div style="height: 6px; background: rgba(255, 255, 255, 0.05); border-radius: 3px; overflow: hidden;">
                  <div style="height: 100%; width: 15%; background: #ffbc00; border-radius: 3px;"></div>
                </div>
              </div>
            </div>
          </div>

          <!-- Slicing controls -->
          <div class="analysis-card" style="padding: 12px; display: flex; flex-direction: column; gap: 10px;">
            <h4 style="margin: 0; font-size: 11px; text-transform: uppercase; color: #8ba4bd;">Flow Streamline Controls</h4>
            
            <div style="display: flex; flex-direction: column; gap: 4px;">
              <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd;">
                <span>Streamline Density</span><span id="density-val">40 l/m</span>
              </div>
              <input type="range" min="10" max="100" value="40" class="cfd-slider" style="accent-color: #4f94ff;" />
            </div>

            <div style="display: flex; flex-direction: column; gap: 4px;">
              <div style="display: flex; justify-content: space-between; font-size: 10px; color: #8ba4bd;">
                <span>Velocity Scale</span><span id="scale-val">1.2x</span>
              </div>
              <input type="range" min="5" max="30" value="12" class="cfd-slider" style="accent-color: #ff007f;" />
            </div>

            <label style="display:flex; justify-content:space-between; align-items:center; font-size:10px; color:#8ba4bd;">
              <span>CHT Temperature Overlay</span>
              <input type="checkbox" id="cht-overlay-toggle" style="accent-color:#ffbc00;" />
            </label>

            <label style="display:flex; justify-content:space-between; align-items:center; gap:8px; font-size:10px; color:#8ba4bd;">
              <span>Streamline Color</span>
              <select id="stream-color-map" style="background:rgba(255,255,255,0.05); color:white; border:1px solid rgba(255,255,255,0.1); border-radius:4px; font-size:10px;">
                <option value="velocity">Velocity</option>
                <option value="thermal">Thermal</option>
                <option value="rainbow">Rainbow</option>
              </select>
            </label>
          </div>
        </div>
      `;

      cfdCanvas = document.getElementById("cfd-residuals-canvas");
      initConvergencePlot(cfdCanvas);
      if (!animationFrameId) {
        animateResiduals();
      }

      body.querySelectorAll("[data-cfd-overlay]").forEach((button) => {
        button.addEventListener("click", () => callbacks.onOverlayChange?.({
          solver: "cfd",
          overlay: button.dataset.cfdOverlay,
          shapeId: selected.objectId,
          result: cfd,
        }));
      });

      // Slider visual synchronization
      body.querySelectorAll(".cfd-slider").forEach((slider, idx) => {
        slider.addEventListener("input", (e) => {
          if (idx === 0) {
            body.querySelector("#density-val").textContent = `${e.target.value} l/m`;
            callbacks.onDensityChange?.(Number(e.target.value));
          } else {
            body.querySelector("#scale-val").textContent = `${(e.target.value / 10).toFixed(1)}x`;
            callbacks.onScaleChange?.(Number(e.target.value) / 10);
          }
        });
      });

      body.querySelector("#cht-overlay-toggle")?.addEventListener("change", (event) => {
        callbacks.onOverlayChange?.({ overlay: "cht_temperature", enabled: event.target.checked });
      });
      body.querySelector("#stream-color-map")?.addEventListener("change", (event) => {
        callbacks.onColorMapChange?.(event.target.value);
      });
    }
  };
}
