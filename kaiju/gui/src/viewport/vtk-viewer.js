import * as THREE from "three";

function escapeHtml(value = "") {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

export class VtkViewer {
  constructor(container, options = {}) {
    this.container = container;
    this.options = options;
    this.dataset = null;
    this.mode = "surface";
    this.renderer = null;
    this.scene = null;
    this.camera = null;
    this.animationId = null;
    this.root = document.createElement("div");
    this.root.className = "vtk-viewer";
    Object.assign(this.root.style, {
      minHeight: "360px",
      border: "1px solid rgba(73, 144, 255, 0.28)",
      borderRadius: "18px",
      overflow: "hidden",
      background: "linear-gradient(145deg, rgba(3, 12, 28, 0.96), rgba(7, 24, 51, 0.82))",
      position: "relative",
    });
    this.container.appendChild(this.root);
    this.renderEmpty();
  }

  setMode(mode = "surface") {
    this.mode = ["surface", "contour", "slice", "streamlines", "volume"].includes(mode) ? mode : "surface";
    if (this.dataset) this.renderDataset();
  }

  loadDataset(dataset = {}) {
    this.dataset = {
      url: dataset.url || dataset.path || "",
      path: dataset.path || dataset.url || "",
      type: dataset.type || this._typeFromPath(dataset.path || dataset.url || ""),
      label: dataset.label || "Simulation dataset",
    };
    this.mode = dataset.mode || this.mode;
    this.renderDataset();
    return this.dataset;
  }

  clear() {
    this.dataset = null;
    this._disposeRenderer();
    this.renderEmpty();
  }

  destroy() {
    this._disposeRenderer();
    this.root.remove();
  }

  renderEmpty() {
    this._disposeRenderer();
    this.root.innerHTML = `
      <div style="padding:24px; display:grid; gap:10px; place-items:center; min-height:320px; text-align:center; color:#b8d7ff;">
        <strong style="font-size:18px; color:#fff;">Advanced solver visualization</strong>
        <span style="max-width:560px;">Load a .vtk/.vtu result or a Kaiju field JSON URL to inspect ParaView/VTK.js-style contours, slices, streamlines, and scalar overlays.</span>
      </div>
    `;
  }

  renderDataset() {
    const dataset = this.dataset || {};
    const canFetch = /^https?:\/\//i.test(dataset.url) || dataset.url.startsWith("/");
    this._disposeRenderer();
    if (!canFetch) {
      this.root.innerHTML = `
        <div style="padding:22px; color:#cfe5ff; display:grid; gap:14px;">
          <span style="text-transform:uppercase; letter-spacing:.14em; color:#79b7ff; font-size:11px;">VTK dataset queued</span>
          <strong style="font-size:18px; color:#fff;">${escapeHtml(dataset.label)}</strong>
          <code style="white-space:pre-wrap; color:#9fd0ff;">${escapeHtml(dataset.path || dataset.url)}</code>
          <p style="margin:0; color:#9dbad6;">Local filesystem VTK files are registered here. Expose them through the simulation field endpoint or a static URL to render them directly.</p>
          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <span class="badge">${escapeHtml(dataset.type || "vtk")}</span>
            <span class="badge">${escapeHtml(this.mode)}</span>
          </div>
        </div>
      `;
      return;
    }
    this._renderFetchedDataset(dataset);
  }

  async _renderFetchedDataset(dataset) {
    this.root.innerHTML = `
      <div data-role="stage" style="height:420px; position:relative;"></div>
      <div style="position:absolute; left:14px; top:14px; padding:10px 12px; border:1px solid rgba(73,144,255,.42); border-radius:14px; background:rgba(2,10,22,.76); color:#d8ecff; font:12px ui-monospace,Consolas,monospace;">
        <b>${escapeHtml(dataset.label)}</b><br>${escapeHtml(this.mode)}<br>${escapeHtml(dataset.type || "auto")}
      </div>
    `;
    const stage = this.root.querySelector("[data-role='stage']");
    try {
      const response = await fetch(dataset.url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const text = await response.text();
      const parsed = this._parseDatasetText(text, dataset);
      this._mountThreeStage(stage, parsed);
    } catch (error) {
      stage.innerHTML = `
        <div style="height:100%; display:grid; place-items:center; padding:24px; text-align:center; color:#ffb9c4;">
          <span>Could not load visualization dataset: ${escapeHtml(error.message || String(error))}</span>
        </div>
      `;
    }
  }

  _mountThreeStage(stage, field) {
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x020a16);
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100000);
    this.camera.position.set(160, 130, 160);
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    stage.innerHTML = "";
    stage.appendChild(this.renderer.domElement);

    const geometry = new THREE.BufferGeometry();
    const positions = [];
    const colors = [];
    const min = Number(field.min_value ?? Math.min(...field.values, 0));
    const max = Number(field.max_value ?? Math.max(...field.values, 1));
    const span = Math.max(max - min, 1e-12);
    field.nodes.forEach((point, index) => {
      positions.push(Number(point[0]), Number(point[1]), Number(point[2]));
      const t = Math.max(0, Math.min(1, (Number(field.values[index] ?? min) - min) / span));
      const color = this._jetColor(t);
      colors.push(color.r, color.g, color.b);
    });
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    geometry.computeBoundingBox();

    const points = new THREE.Points(
      geometry,
      new THREE.PointsMaterial({ size: 2.2, vertexColors: true, sizeAttenuation: true })
    );
    this.scene.add(points);
    this.scene.add(new THREE.AmbientLight(0xffffff, 1.0));
    this._fitCameraToGeometry(geometry);

    const resize = () => {
      const width = stage.clientWidth || 640;
      const height = stage.clientHeight || 420;
      this.camera.aspect = width / Math.max(height, 1);
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(width, height, false);
    };
    resize();
    this.resizeHandler = resize;
    window.addEventListener("resize", resize);
    const animate = () => {
      points.rotation.y += 0.0018;
      this.renderer.render(this.scene, this.camera);
      this.animationId = requestAnimationFrame(animate);
    };
    animate();
  }

  _parseDatasetText(text, dataset) {
    const trimmed = text.trim();
    if (trimmed.startsWith("{")) return this._fieldFromJsonPayload(JSON.parse(trimmed));
    if ((dataset.type || "").toLowerCase() === "vtu" || trimmed.includes("<VTKFile")) return this._fieldFromVtuXml(trimmed);
    return this._fieldFromLegacyVtk(trimmed);
  }

  _fieldFromJsonPayload(payload) {
    const field = payload.field || payload;
    const samples = Array.isArray(field.samples) ? field.samples : [];
    const nodes = [];
    const values = [];
    samples.forEach((sample) => {
      const point = sample.position || sample.point || sample;
      if (point?.x === undefined) return;
      nodes.push([Number(point.x), Number(point.y), Number(point.z)]);
      values.push(Number(sample.value ?? sample.normalized ?? 0));
    });
    if (!nodes.length && Array.isArray(field.nodes)) {
      field.nodes.forEach((point, index) => {
        nodes.push([Number(point[0]), Number(point[1]), Number(point[2])]);
        values.push(Number(field.scalar_values?.[index] ?? field.values?.[index] ?? 0));
      });
    }
    return { nodes, values, min_value: field.min_value, max_value: field.max_value };
  }

  _fieldFromLegacyVtk(text) {
    const tokens = text.split(/\s+/);
    const pointsIndex = tokens.findIndex((token) => token.toUpperCase() === "POINTS");
    if (pointsIndex < 0) throw new Error("No POINTS section found in VTK file.");
    const count = Number(tokens[pointsIndex + 1]);
    const start = pointsIndex + 3;
    const rawPoints = tokens.slice(start, start + count * 3).map(Number);
    const nodes = [];
    for (let i = 0; i < rawPoints.length; i += 3) nodes.push([rawPoints[i], rawPoints[i + 1], rawPoints[i + 2]]);
    let values = nodes.map((_point, index) => index);
    const scalarsIndex = tokens.findIndex((token) => token.toUpperCase() === "SCALARS");
    if (scalarsIndex >= 0) {
      let dataIndex = scalarsIndex + 3;
      if (tokens[dataIndex]?.toUpperCase() === "LOOKUP_TABLE") dataIndex += 2;
      values = tokens.slice(dataIndex, dataIndex + count).map(Number);
    }
    return { nodes, values };
  }

  _fieldFromVtuXml(text) {
    const doc = new DOMParser().parseFromString(text, "text/xml");
    const pointArray = [...doc.querySelectorAll("Points DataArray")][0];
    if (!pointArray) throw new Error("No VTU points found.");
    const rawPoints = pointArray.textContent.trim().split(/\s+/).map(Number);
    const nodes = [];
    for (let i = 0; i < rawPoints.length; i += 3) nodes.push([rawPoints[i], rawPoints[i + 1], rawPoints[i + 2]]);
    const dataArray = [...doc.querySelectorAll("PointData DataArray")][0];
    const values = dataArray ? dataArray.textContent.trim().split(/\s+/).slice(0, nodes.length).map(Number) : nodes.map((_point, index) => index);
    return { nodes, values };
  }

  _fitCameraToGeometry(geometry) {
    const box = geometry.boundingBox || new THREE.Box3();
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const radius = Math.max(size.length() * 0.5, 20);
    this.camera.position.copy(center.clone().add(new THREE.Vector3(1, 0.75, 1).normalize().multiplyScalar(radius * 2.7)));
    this.camera.lookAt(center);
    this.camera.near = Math.max(radius / 1000, 0.01);
    this.camera.far = Math.max(radius * 20, 1000);
    this.camera.updateProjectionMatrix();
  }

  _jetColor(t) {
    return new THREE.Color(
      Math.max(0, Math.min(1, 1.5 - Math.abs(4 * t - 3))),
      Math.max(0, Math.min(1, 1.5 - Math.abs(4 * t - 2))),
      Math.max(0, Math.min(1, 1.5 - Math.abs(4 * t - 1)))
    );
  }

  _disposeRenderer() {
    if (this.animationId) cancelAnimationFrame(this.animationId);
    this.animationId = null;
    if (this.resizeHandler) window.removeEventListener("resize", this.resizeHandler);
    this.resizeHandler = null;
    this.scene?.traverse?.((child) => {
      child.geometry?.dispose?.();
      if (Array.isArray(child.material)) child.material.forEach((material) => material.dispose?.());
      else child.material?.dispose?.();
    });
    this.renderer?.dispose?.();
    this.renderer = null;
    this.scene = null;
    this.camera = null;
  }

  _typeFromPath(path = "") {
    const lower = String(path).toLowerCase();
    if (lower.endsWith(".vtu")) return "vtu";
    if (lower.endsWith(".vtk")) return "vtk";
    if (lower.endsWith(".json")) return "field-json";
    return "dataset";
  }
}
