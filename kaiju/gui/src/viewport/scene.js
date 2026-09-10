import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { applyScalarColors, createShapeObject, disposeShapeObject, scalarToColor, setShapeSelection, setWireframeOverlay, updateShapeObject, globalClippingPlanes } from "./mesh-loader.js";
import { SelectionController } from "./selection.js";
import { createViewGizmo } from "./gizmo.js";
import { ManipulatorController } from "./manipulators.js";
import { MeasurementController } from "./measurement.js";

export class KaijuScene extends EventTarget {
  constructor(container, options = {}) {
    super();
    this.container = container;
    this.theme = options.theme ?? "light";
    this.objectRoot = new THREE.Group();
    this.objectMap = new Map();
    this.componentBboxMap = new Map();
    this.assemblyExplodeFactor = 0;
    this.activeAssembly = null;
    this.selectedId = null;
    this.gridVisible = true;
    this.viewMode = "persp";
    this.shadingMode = "solid";
    this.transientAnimation = null;
    this.jointGizmoRoot = new THREE.Group();
    this.fpsFrameCount = 0;
    this.fpsLastMs = performance.now();

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.1, 8000);
    this.camera.position.set(210, 160, 210);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: "high-performance"
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.enableRotate = true;
    this.controls.enablePan = true;
    this.controls.enableZoom = true;
    this.controls.screenSpacePanning = true;
    this.controls.minAzimuthAngle = -Infinity;
    this.controls.maxAzimuthAngle = Infinity;
    this.controls.minPolarAngle = 0;
    this.controls.maxPolarAngle = Math.PI;
    this.controls.maxDistance = 100000;
    this.controls.minDistance = 0.5;
    this.controls.rotateSpeed = 0.8;
    this.controls.zoomSpeed = 1.1;
    this.controls.panSpeed = 0.9;
    this.controls.mouseButtons = {
      LEFT: THREE.MOUSE.ROTATE,
      MIDDLE: THREE.MOUSE.DOLLY,
      RIGHT: THREE.MOUSE.PAN
    };
    this.controls.touches = {
      ONE: THREE.TOUCH.ROTATE,
      TWO: THREE.TOUCH.DOLLY_PAN
    };
    this.controls.target.set(0, 20, 0);

    this.scene.fog = new THREE.FogExp2(0x061428, 0.00105);

    const ambient = new THREE.HemisphereLight(0xffffff, 0xa4b8cc, 1.35);
    this.scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xffffff, 1.4);
    keyLight.position.set(220, 240, 170);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(2048, 2048);
    keyLight.shadow.camera.near = 1;
    keyLight.shadow.camera.far = 1200;
    keyLight.shadow.camera.left = -300;
    keyLight.shadow.camera.right = 300;
    keyLight.shadow.camera.top = 300;
    keyLight.shadow.camera.bottom = -300;
    this.scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight(0x9fc5ff, 0.55);
    fillLight.position.set(-180, 130, -140);
    this.scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight(0x4a9eff, 0.82);
    rimLight.position.set(-260, 210, 260);
    this.scene.add(rimLight);

    this.grid = new THREE.GridHelper(900, 90, 0x8ba4bd, 0xcfdbe8);
    this.grid.position.y = -0.5;
    this.objectRoot.add(this.grid);

    this.farGrid = new THREE.GridHelper(2400, 96, 0x183457, 0x0e2440);
    this.farGrid.position.y = -0.55;
    this.objectRoot.add(this.farGrid);

    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(1200, 1200),
      new THREE.ShadowMaterial({ opacity: 0.08 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -1;
    floor.receiveShadow = true;
    this.objectRoot.add(floor);
    this.objectRoot.add(this.jointGizmoRoot);
    this.bboxRoot = new THREE.Group();
    this.objectRoot.add(this.bboxRoot);
    this.interrogationRoot = new THREE.Group();
    this.interrogationRoot.name = "interrogation_overlays";
    this.objectRoot.add(this.interrogationRoot);
    this.simOverlayRoot = new THREE.Group();
    this.simOverlayRoot.name = "simulation_field_overlays";
    this.objectRoot.add(this.simOverlayRoot);
    this.simulationParticles = [];
    this.simLegend = this._createSimulationLegend();

    this.scene.add(this.objectRoot);

    this.selection = new SelectionController(this.renderer, this.camera, () => Array.from(this.objectMap.values()).map((entry) => entry.group));
    this.selection.setHighlightScene(this.scene);
    this.selection.addEventListener("select", (event) => {
      this.selectShape(event.detail.objectId ?? null);
      options.onSelect?.(event.detail);
    });

    this.measurements = new MeasurementController({
      scene: this.scene,
      camera: this.camera,
      renderer: this.renderer
    });
    this.measurements.addEventListener("measurement", (event) => {
      this.dispatchEvent(new CustomEvent("measurement", { detail: event.detail }));
    });

    this.manipulators = new ManipulatorController({
      scene: this.scene,
      camera: this.camera,
      renderer: this.renderer,
      controls: this.controls,
      getObject: (objectId) => this.objectMap.get(objectId)?.group || null
    });
    this.manipulators.addEventListener("modechange", (event) => {
      this.dispatchEvent(new CustomEvent("manipulator-mode", { detail: event.detail }));
    });
    this.manipulators.addEventListener("transformchange", (event) => {
      this.dispatchEvent(new CustomEvent("manipulator-transform", { detail: event.detail }));
    });
    this.manipulators.addEventListener("transformcommit", (event) => {
      this.dispatchEvent(new CustomEvent("manipulator-command", { detail: this._manipulatorCommandFromEvent(event.detail) }));
    });
    this.manipulators.addEventListener("transientcommand", (event) => {
      this.dispatchEvent(new CustomEvent("manipulator-preview", { detail: event.detail }));
    });

    this.gizmo = createViewGizmo(container, {
      onAlign: (vector) => this.alignCamera(vector)
    });

    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(container);
    this.updateTheme(this.theme);
    this.resize();
    this.animate = this.animate.bind(this);
    this.rafId = window.requestAnimationFrame(this.animate);
  }

  addOrUpdateShape(payload) {
    const existing = this.objectMap.get(payload.objectId);
    if (existing) {
      updateShapeObject(existing.group, payload, this.theme);
      existing.label = payload.label;
    } else {
      const group = createShapeObject(payload, this.theme);
      group.userData.objectId = payload.objectId;
      group.userData.label = payload.label;
      this.objectRoot.add(group);
      this.objectMap.set(payload.objectId, { group, label: payload.label });
    }

    if (!this.selectedId) {
      this.selectShape(payload.objectId);
    } else {
      this._applyShadingToGroup(this.objectMap.get(payload.objectId)?.group, payload.objectId === this.selectedId);
    }
  }

  removeShape(objectId) {
    const entry = this.objectMap.get(objectId);
    if (entry) {
      this.objectRoot.remove(entry.group);
      disposeShapeObject(entry.group);
      this.objectMap.delete(objectId);
    }
  }

  setShapeVisibility(objectId, visible = true) {
    const entry = this.objectMap.get(objectId);
    if (!entry?.group) return false;
    entry.group.visible = !!visible;
    return true;
  }

  selectShape(objectId) {
    this.selectedId = objectId;
    for (const [id, entry] of this.objectMap.entries()) {
      setShapeSelection(entry.group, id === objectId, this.theme);
      this._applyShadingToGroup(entry.group, id === objectId);
    }
    this.manipulators?.setSelection(objectId);
  }

  focusShape(objectId) {
    const entry = this.objectMap.get(objectId);
    if (!entry) {
      return;
    }

    const box = new THREE.Box3().setFromObject(entry.group);
    this._frameBox(box);
  }

  focusAll() {
    const box = new THREE.Box3();
    for (const entry of this.objectMap.values()) {
      if (entry.group.visible === false) continue;
      box.expandByObject(entry.group);
    }
    if (box.isEmpty()) {
      return;
    }
    this._frameBox(box);
  }

  alignCamera(vector) {
    const direction = new THREE.Vector3(vector.x, vector.y, vector.z).normalize();
    const distance = Math.max(this.camera.position.distanceTo(this.controls.target), 220);
    this.camera.position.copy(this.controls.target.clone().add(direction.multiplyScalar(distance)));
    this.camera.updateProjectionMatrix();
    this.controls.update();
  }

  setViewMode(mode = "persp") {
    const safeMode = ["persp", "top", "front", "side"].includes(mode) ? mode : "persp";
    this.viewMode = safeMode;
    const directions = {
      persp: new THREE.Vector3(1, 0.68, 1),
      top: new THREE.Vector3(0, 1, 0),
      front: new THREE.Vector3(0, 0, 1),
      side: new THREE.Vector3(1, 0, 0)
    };
    this.camera.up.copy(safeMode === "top" ? new THREE.Vector3(0, 0, -1) : new THREE.Vector3(0, 1, 0));
    this.alignCamera(directions[safeMode]);
    return safeMode;
  }

  toggleGrid() {
    this.gridVisible = !this.gridVisible;
    this.grid.visible = this.gridVisible;
    this.farGrid.visible = this.gridVisible;
    return this.gridVisible;
  }

  updateTheme(theme) {
    this.theme = theme;
    const isDark = theme === "dark";
    const background = isDark ? 0x061428 : 0xeaf1f8;
    this.renderer.setClearColor(background, 1);
    this.scene.background = new THREE.Color(background);
    this.scene.fog = new THREE.FogExp2(background, isDark ? 0.00105 : 0.00072);
    [this.grid, this.farGrid].forEach((grid, gridIndex) => {
      const materials = Array.isArray(grid.material) ? grid.material : [grid.material];
      materials.forEach((material, index) => {
        material.color = new THREE.Color(
          gridIndex === 1
            ? (isDark ? 0x13325a : 0xb9cadc)
            : index === 0
              ? (isDark ? 0x315987 : 0x8fa8c1)
              : (isDark ? 0x183759 : 0xc6d5e4)
        );
        material.opacity = gridIndex === 1 ? (isDark ? 0.16 : 0.22) : (isDark ? 0.38 : 0.46);
        material.transparent = true;
        material.depthWrite = false;
      });
    });
    for (const [id, entry] of this.objectMap.entries()) {
      setShapeSelection(entry.group, id === this.selectedId, theme);
      this._applyShadingToGroup(entry.group, id === this.selectedId);
    }
  }

  setShadingMode(mode = "solid") {
    const safeMode = ["solid", "wire", "ghost", "xray"].includes(mode) ? mode : "solid";
    this.shadingMode = safeMode;
    for (const [id, entry] of this.objectMap.entries()) {
      setShapeSelection(entry.group, id === this.selectedId, this.theme);
      this._applyShadingToGroup(entry.group, id === this.selectedId);
    }
    return safeMode;
  }

  getSceneStats() {
    let triangleCount = 0;
    let vertexCount = 0;
    this.objectMap.forEach((entry) => {
      const geometry = entry.group.userData.mesh?.geometry;
      if (geometry?.index) {
        triangleCount += geometry.index.count / 3;
      }
      if (geometry?.attributes?.position) {
        vertexCount += geometry.attributes.position.count;
      }
    });
    return {
      objectCount: this.objectMap.size,
      triangleCount,
      vertexCount
    };
  }

  setSlicing(enabled, height = 0) {
    this.renderer.localClippingEnabled = true;
    globalClippingPlanes.length = 0;
    if (enabled) {
      const plane = new THREE.Plane(new THREE.Vector3(0, -1, 0), height);
      globalClippingPlanes.push(plane);
    }
  }

  applyScalarField(objectId, scalars = [], palette = "viridis") {
    const entry = this.objectMap.get(objectId || this.selectedId);
    const mesh = entry?.group?.userData?.mesh;
    if (!mesh?.geometry) return false;
    const applied = applyScalarColors(mesh.geometry, scalars, palette);
    if (applied) {
      mesh.material.vertexColors = true;
      mesh.material.needsUpdate = true;
    }
    return applied;
  }

  applyAnalyticalField(objectId, options = {}) {
    const entry = this.objectMap.get(objectId || this.selectedId);
    const mesh = entry?.group?.userData?.mesh;
    const geometry = mesh?.geometry;
    const positions = geometry?.getAttribute("position");
    if (!geometry || !positions?.count) return false;

    geometry.computeBoundingBox();
    const box = geometry.boundingBox || new THREE.Box3();
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const inv = {
      x: 1 / Math.max(size.x * 0.5, 1e-6),
      y: 1 / Math.max(size.y * 0.5, 1e-6),
      z: 1 / Math.max(size.z * 0.5, 1e-6)
    };
    const profile = String(options.profile || options.name || "stress").toLowerCase();
    const values = [];
    for (let i = 0; i < positions.count; i++) {
      const x = (positions.getX(i) - center.x) * inv.x;
      const y = (positions.getY(i) - center.y) * inv.y;
      const z = (positions.getZ(i) - center.z) * inv.z;
      const r = Math.min(1, Math.sqrt(x * x + y * y));
      let v = 0.5;
      if (profile.includes("aero") || profile.includes("pressure")) {
        const leading = 1 - Math.max(0, z);
        const suction = Math.exp(-3.0 * Math.abs(y)) * (0.65 + 0.35 * Math.max(0, -x));
        v = 0.18 + 0.52 * leading + 0.30 * suction;
      } else if (profile.includes("wing_root") || profile.includes("root_stress")) {
        const root = Math.exp(-3.2 * Math.abs(y));
        const skin = 0.35 + 0.65 * Math.abs(x);
        v = 0.12 + 0.78 * root * skin;
      } else if (profile.includes("nozzle") && profile.includes("thermal")) {
        const throat = Math.exp(-4.0 * Math.abs(z));
        v = 0.12 + 0.68 * throat + 0.20 * (1 - r);
      } else if (profile.includes("hoop") || profile.includes("nozzle")) {
        v = 0.18 + 0.62 * Math.exp(-2.4 * Math.abs(z)) + 0.20 * r;
      } else if (profile.includes("radial") || profile.includes("thermal")) {
        v = 0.15 + 0.70 * r + 0.15 * Math.sin(Math.atan2(y, x) * 8);
      } else if (profile.includes("flux") || profile.includes("slot")) {
        v = 0.35 + 0.55 * Math.abs(Math.sin(Math.atan2(y, x) * 6));
      } else {
        v = 0.2 + 0.8 * Math.max(Math.abs(x), Math.abs(y), Math.abs(z));
      }
      values.push(Math.max(0, Math.min(1, v)));
    }

    const applied = applyScalarColors(geometry, values, options.palette || "thermal");
    if (applied) {
      mesh.material.vertexColors = true;
      mesh.material.needsUpdate = true;
    }
    return applied;
  }

  applySampledField(objectId, field = {}) {
    const entry = this.objectMap.get(objectId || this.selectedId);
    const mesh = entry?.group?.userData?.mesh;
    const geometry = mesh?.geometry;
    const positions = geometry?.getAttribute("position");
    const samples = Array.isArray(field.samples)
      ? field.samples
      : (Array.isArray(field.nodes) && Array.isArray(field.scalar_values))
        ? field.nodes.map((point, index) => ({
            position: { x: point[0], y: point[1], z: point[2] },
            value: field.scalar_values[index],
          }))
        : [];
    if (!geometry || !positions?.count || !samples.length) return false;

    const cleanSamples = samples
      .map((sample) => {
        const point = sample.position || sample.point || {};
        const value = Number(sample.normalized ?? sample.value);
        return {
          x: Number(point.x ?? sample.x),
          y: Number(point.y ?? sample.y),
          z: Number(point.z ?? sample.z),
          value
        };
      })
      .filter((sample) => Number.isFinite(sample.x) && Number.isFinite(sample.y) && Number.isFinite(sample.z) && Number.isFinite(sample.value));
    if (!cleanSamples.length) return false;

    const sampleBox = new THREE.Box3();
    cleanSamples.forEach((sample) => sampleBox.expandByPoint(new THREE.Vector3(sample.x, sample.y, sample.z)));
    const size = sampleBox.getSize(new THREE.Vector3());
    const cellSize = Math.max(size.length() / Math.cbrt(cleanSamples.length) * 1.4, 1e-6);
    const origin = sampleBox.min.clone();
    const buckets = new Map();
    const keyFor = (x, y, z) => {
      const ix = Math.floor((x - origin.x) / cellSize);
      const iy = Math.floor((y - origin.y) / cellSize);
      const iz = Math.floor((z - origin.z) / cellSize);
      return `${ix},${iy},${iz}`;
    };
    cleanSamples.forEach((sample) => {
      const key = keyFor(sample.x, sample.y, sample.z);
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(sample);
    });

    const nearestValue = (x, y, z) => {
      const ix = Math.floor((x - origin.x) / cellSize);
      const iy = Math.floor((y - origin.y) / cellSize);
      const iz = Math.floor((z - origin.z) / cellSize);
      let best = null;
      let bestDist = Infinity;
      for (let radius = 0; radius <= 3; radius++) {
        for (let dx = -radius; dx <= radius; dx++) {
          for (let dy = -radius; dy <= radius; dy++) {
            for (let dz = -radius; dz <= radius; dz++) {
              const bucket = buckets.get(`${ix + dx},${iy + dy},${iz + dz}`);
              if (!bucket) continue;
              for (const sample of bucket) {
                const dist = (sample.x - x) ** 2 + (sample.y - y) ** 2 + (sample.z - z) ** 2;
                if (dist < bestDist) {
                  bestDist = dist;
                  best = sample;
                }
              }
            }
          }
        }
        if (best) break;
      }
      return best?.value ?? cleanSamples[0].value;
    };

    const values = [];
    for (let i = 0; i < positions.count; i++) {
      values.push(nearestValue(positions.getX(i), positions.getY(i), positions.getZ(i)));
    }
    const applied = applyScalarColors(geometry, values, field.palette || "rainbow");
    if (applied) {
      mesh.material.vertexColors = true;
      mesh.material.needsUpdate = true;
      this._updateSimulationLegend(field);
    }
    return applied;
  }

  clearSimulationOverlays() {
    this._clearSimulationOverlayGeometry(true);
  }

  _clearSimulationOverlayGeometry(hideLegend = false) {
    this.simOverlayRoot?.children?.slice().forEach((child) => {
      this.simOverlayRoot.remove(child);
      this._disposeObjectTree(child);
    });
    this.simulationParticles = [];
    if (hideLegend && this.simLegend) this.simLegend.hidden = true;
  }

  setSimulationStreamlinesFromData(objectId, streamlineField = {}, options = {}) {
    const entry = this.objectMap.get(objectId || this.selectedId);
    if (!entry?.group) return false;
    const lines = Array.isArray(streamlineField.lines) ? streamlineField.lines : [];
    if (!lines.length) return false;

    const velocities = lines
      .map((line) => Number(line.velocity_magnitude ?? line.velocity ?? 0))
      .filter(Number.isFinite);
    const minVelocity = Number(streamlineField.min_velocity ?? Math.min(...velocities, 0));
    const maxVelocity = Number(streamlineField.max_velocity ?? Math.max(...velocities, 1));
    const span = Math.max(maxVelocity - minVelocity, 1e-9);
    const radius = Number(options.radius_mm ?? options.radius ?? 0.22);
    const maxLines = Math.max(1, Math.min(Number(options.max_lines ?? 160), lines.length));

    this._clearSimulationOverlayGeometry(false);
    lines.slice(0, maxLines).forEach((rawLine, index) => {
      const points = (Array.isArray(rawLine.points) ? rawLine.points : [])
        .map((point) => this._streamlinePointToVector(point))
        .filter(Boolean);
      if (points.length < 2) return;

      const normalized = Math.max(0, Math.min(1, (Number(rawLine.velocity_magnitude ?? 0) - minVelocity) / span));
      const color = scalarToColor(normalized, options.palette || "rainbow");
      const material = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.62,
        depthWrite: false,
      });

      let object;
      try {
        const curve = new THREE.CatmullRomCurve3(points);
        const geometry = new THREE.TubeGeometry(curve, Math.max(4, points.length * 2), radius, 6, false);
        object = new THREE.Mesh(geometry, material);
      } catch {
        const geometry = new THREE.BufferGeometry().setFromPoints(points);
        object = new THREE.Line(geometry, new THREE.LineBasicMaterial({
          color,
          transparent: true,
          opacity: 0.74,
          depthWrite: false,
        }));
      }
      object.name = `solver_streamline_${index}`;
      this.simOverlayRoot.add(object);

      if (index < 72) {
        const particle = new THREE.Mesh(
          new THREE.SphereGeometry(radius * 2.4, 8, 6),
          new THREE.MeshBasicMaterial({ color: 0xdff4ff, transparent: true, opacity: 0.92, depthWrite: false })
        );
        particle.userData.streamlinePoints = points;
        particle.userData.streamlineOffset = index / Math.max(maxLines, 1);
        particle.position.copy(points[0]);
        this.simulationParticles.push(particle);
        this.simOverlayRoot.add(particle);
      }
    });
    return true;
  }

  setSimulationStreamlines(objectId, options = {}) {
    const entry = this.objectMap.get(objectId || this.selectedId);
    if (!entry?.group) return false;
    this._clearSimulationOverlayGeometry(false);

    const box = new THREE.Box3().setFromObject(entry.group);
    if (box.isEmpty()) return false;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const axis = String(options.axis || "z").toLowerCase();
    const count = Math.max(8, Math.min(96, Number(options.count || 36)));
    const wake = Math.max(size.length() * 0.45, Number(options.wake_length_mm || 120));
    const mat = new THREE.LineBasicMaterial({
      color: 0xd7e7ff,
      transparent: true,
      opacity: 0.62,
      depthWrite: false
    });

    for (let i = 0; i < count; i++) {
      const t = count === 1 ? 0.5 : i / (count - 1);
      const ring = (i % 2 ? -1 : 1) * (0.18 + 0.82 * t);
      const lane = (((i * 7) % count) / Math.max(count - 1, 1)) * 2 - 1;
      const points = [];
      for (let j = 0; j < 34; j++) {
        const u = j / 33;
        const bend = Math.sin(u * Math.PI * 2 + i * 0.41) * 0.035;
        const p = new THREE.Vector3();
        if (axis === "x") {
          p.set(box.min.x - wake * 0.2 + u * (size.x + wake), center.y + lane * size.y * 0.62 + bend * size.y, center.z + ring * size.z * 0.62);
        } else if (axis === "y") {
          p.set(center.x + ring * size.x * 0.62, box.min.y - wake * 0.2 + u * (size.y + wake), center.z + lane * size.z * 0.62 + bend * size.z);
        } else {
          p.set(center.x + lane * size.x * 0.62 + bend * size.x, center.y + ring * size.y * 0.62, box.min.z - wake * 0.2 + u * (size.z + wake));
        }
        points.push(p);
      }
      const geometry = new THREE.BufferGeometry().setFromPoints(points);
      const line = new THREE.Line(geometry, mat.clone());
      line.name = `streamline_${i}`;
      this.simOverlayRoot.add(line);
    }
    return true;
  }

  applySimulationResult(result = {}) {
    const payload = result?.result || result || {};
    const visualization = payload.visualization || payload.simulation?.visualization || payload.cem_report?.simulation?.visualization || {};
    const objectId = visualization.primary_shape_id || payload.shape_id || payload.shapeId || payload.final_shape_id || payload.finalShapeId || this.selectedId;
    const fields = Array.isArray(visualization.fields) ? visualization.fields : [];
    const solvedField = fields.find((field) => Array.isArray(field.samples) && field.samples.length);
    const vertexField = fields.find((field) => Array.isArray(field.nodes) && Array.isArray(field.scalar_values));
    const streamlines = visualization.streamline_field
      || visualization.streamlines?.field
      || visualization.streamlines?.data
      || payload.streamline_field
      || payload.streamlines;
    if (solvedField) {
      this.applySampledField(objectId, solvedField);
    } else if (vertexField) {
      this.applySampledField(objectId, vertexField);
    } else if (fields.length) {
      this.applyAnalyticalField(objectId, fields[0]);
    } else if (payload.max_von_mises_mpa || payload.stress_field_path) {
      this.applyAnalyticalField(objectId, { profile: "stress", palette: "thermal" });
    } else if (payload.drag_coefficient || payload.pressure_field_path) {
      this.applyAnalyticalField(objectId, { profile: "aero_pressure", palette: "rainbow" });
    }
    if (streamlines?.lines?.length) {
      this.setSimulationStreamlinesFromData(objectId, streamlines, visualization.streamlines || {});
    } else if (visualization.streamlines?.enabled || payload.drag_coefficient || payload.pressure_field_path) {
      this.setSimulationStreamlines(objectId, visualization.streamlines || { axis: "z", count: 36 });
    }
    return !!objectId;
  }

  setWireframeOverlay(objectId, enabled = true) {
    const entry = this.objectMap.get(objectId || this.selectedId);
    if (entry?.group) setWireframeOverlay(entry.group, enabled);
  }

  clearInterrogationOverlays() {
    this.interrogationRoot?.children?.slice().forEach((child) => {
      this.interrogationRoot.remove(child);
      this._disposeObjectTree(child);
    });
  }

  setInterrogationOverlays(overlays = []) {
    this.clearInterrogationOverlays();
    const items = Array.isArray(overlays) ? overlays : [];
    items.forEach((overlay) => {
      if (!overlay || typeof overlay !== "object") return;
      if (overlay.type === "bbox" && overlay.bounds) {
        this._addOverlayBox(overlay.bounds, overlay.severity, overlay.label);
      } else if (overlay.type === "point" && overlay.point) {
        this._addOverlayPoint(overlay.point, overlay.severity, overlay.label);
      } else if (overlay.type === "axes") {
        this._addOverlayAxes(overlay.origin || overlay.point || { x: 0, y: 0, z: 0 }, overlay.length_mm || 25);
      } else if (overlay.type === "clearance_line" && overlay.start && overlay.end) {
        this._addOverlayLine(overlay.start, overlay.end, overlay.severity, overlay.label);
      }
    });
    return items.length;
  }

  setMassPropertiesOverlay(result = {}) {
    const overlays = result?.overlays || [
      result?.center_of_gravity_mm ? { type: "point", point: result.center_of_gravity_mm, label: "Center of gravity", severity: "ok" } : null,
      result?.center_of_gravity_mm ? { type: "axes", origin: result.center_of_gravity_mm, length_mm: 30 } : null,
    ].filter(Boolean);
    return this.setInterrogationOverlays(overlays);
  }

  setTransientAnimation(frames = [], options = {}) {
    this.transientAnimation = {
      frames: Array.isArray(frames) ? frames : [],
      startMs: performance.now(),
      durationMs: Math.max(250, Number(options.durationMs ?? 2000)),
      objectId: options.objectId || this.selectedId,
      palette: options.palette || "thermal"
    };
  }

  setAssemblyJoints(joints = []) {
    this.jointGizmoRoot.clear();
    joints.forEach((joint, index) => {
      const origin = new THREE.Vector3(Number(joint.x ?? index * 35), Number(joint.y ?? 0), Number(joint.z ?? 0));
      const sphere = new THREE.Mesh(
        new THREE.SphereGeometry(4, 16, 12),
        new THREE.MeshBasicMaterial({ color: 0x41d17d })
      );
      sphere.position.copy(origin);
      const axis = new THREE.AxesHelper(18);
      axis.position.copy(origin);
      this.jointGizmoRoot.add(sphere, axis);
    });
  }

  setManipulatorMode(mode = "select") {
    this.manipulators?.setMode(mode);
    return this.manipulators?.mode || "select";
  }

  setSelectionMode(mode = "object") {
    this.selection?.setMode(mode);
  }

  setSnapSettings(settings = {}) {
    this.manipulators?.setSnapSettings(settings);
  }

  undoManipulator() {
    return this.manipulators?.undo?.() || false;
  }

  redoManipulator() {
    return this.manipulators?.redo?.() || false;
  }

  measureSelected(metadata = {}) {
    const objectId = this.selectedId;
    const entry = objectId ? this.objectMap.get(objectId) : null;
    if (!entry) return null;
    return this.measurements.measureObject(objectId, entry.group, metadata);
  }

  clearMeasurements() {
    this.measurements?.clear?.();
  }

  updateAssemblyComponents(assembly = null) {
    this.activeAssembly = assembly;
    const components = Object.values(assembly?.components || {});
    const visibleBboxes = new Set();
    const assemblyBox = this._bboxToBox3(assembly?.bounding_box);
    const assemblyCenter = assemblyBox?.getCenter(new THREE.Vector3()) || new THREE.Vector3();

    components.forEach((component, index) => {
      const geometryId = component.geometry_id || component.id;
      const entry = this.objectMap.get(geometryId);
      const visible = component.visible !== false;
      const loaded = component.loaded !== false;
      if (entry?.group) {
        entry.group.visible = visible && loaded;
        this._applyComponentTransform(entry.group, component, assemblyCenter, index);
      }
      if (visible && !loaded) {
        visibleBboxes.add(component.id);
        this._setComponentBoundingBox(component, assemblyCenter, index);
      } else {
        this._removeComponentBoundingBox(component.id);
      }
    });

    for (const componentId of this.componentBboxMap.keys()) {
      if (!visibleBboxes.has(componentId)) this._removeComponentBoundingBox(componentId);
    }
  }

  setExplodedView(factor = 0, assembly = this.activeAssembly) {
    this.assemblyExplodeFactor = Math.max(0, Number(factor) || 0);
    this.updateAssemblyComponents(assembly);
  }

  dispose() {
    window.cancelAnimationFrame(this.rafId);
    this.resizeObserver.disconnect();
    this.selection.dispose();
    this.measurements.dispose();
    this.manipulators.dispose();
    this.gizmo.destroy();
    this.clearInterrogationOverlays();
    this.clearSimulationOverlays();
    this.objectMap.forEach((entry) => disposeShapeObject(entry.group));
    this.objectMap.clear();
    this.componentBboxMap.forEach((helper) => {
      this.bboxRoot.remove(helper);
      helper.geometry?.dispose?.();
      helper.material?.dispose?.();
    });
    this.componentBboxMap.clear();
    this.controls.dispose();
    this.renderer.dispose();
  }

  animate() {
    this._advanceTransient();
    this._advanceSimulationParticles();
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    this._emitFrameStats();
    this.rafId = window.requestAnimationFrame(this.animate);
  }

  resize() {
    const width = this.container.clientWidth;
    const height = this.container.clientHeight;
    this.camera.aspect = Math.max(width / Math.max(height, 1), 0.1);
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
  }

  _frameBox(box) {
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const radius = Math.max(size.length() * 0.5, 40);
    const distance = radius / Math.tan((this.camera.fov * Math.PI) / 360) * 1.25;
    const direction = new THREE.Vector3(1, 0.7, 1).normalize();
    this.controls.target.copy(center);
    this.camera.position.copy(center.clone().add(direction.multiplyScalar(distance)));
    this.camera.near = Math.max(distance / 200, 0.1);
    this.camera.far = Math.max(distance * 8, 1500);
    this.camera.updateProjectionMatrix();
    this.controls.update();
  }

  _applyShadingToGroup(group, isSelected = false) {
    const { mesh, wire } = group?.userData ?? {};
    if (!mesh?.material || !wire?.material) return;

    const mode = this.shadingMode;
    mesh.visible = true;
    wire.visible = mode !== "solid";

    mesh.material.wireframe = mode === "wire";
    mesh.material.transparent = mode === "wire" || mode === "ghost" || mode === "xray";
    mesh.material.opacity = mode === "wire" ? 0.48 : mode === "ghost" ? 0.34 : mode === "xray" ? 0.14 : 1;
    mesh.material.depthWrite = mode !== "wire" && mode !== "ghost" && mode !== "xray";
    mesh.material.depthTest = mode !== "xray";
    mesh.material.side = mode === "xray" ? THREE.DoubleSide : THREE.FrontSide;
    if (mode === "wire") {
      mesh.material.color = new THREE.Color(isSelected ? 0xc8ddff : 0x2367b5);
      mesh.material.emissive = new THREE.Color(isSelected ? 0x1e5ea8 : 0x0b356b);
      mesh.material.emissiveIntensity = isSelected ? 0.5 : 0.28;
    }
    mesh.material.needsUpdate = true;

    wire.material.transparent = true;
    wire.material.opacity = mode === "wire" ? 0.96 : mode === "xray" ? 0.88 : mode === "ghost" ? 0.55 : isSelected ? 0.76 : 0.44;
    if (mode === "wire") {
      wire.material.color = new THREE.Color(isSelected ? 0xf8fbff : 0x6fa4dd);
    }
    wire.material.depthWrite = false;
    wire.material.depthTest = mode !== "xray";
    wire.material.needsUpdate = true;
  }

  _advanceTransient() {
    const animation = this.transientAnimation;
    if (!animation?.frames?.length) return;
    const t = ((performance.now() - animation.startMs) % animation.durationMs) / animation.durationMs;
    const index = Math.min(animation.frames.length - 1, Math.floor(t * animation.frames.length));
    const frame = animation.frames[index];
    if (frame?.scalars) {
      this.applyScalarField(animation.objectId, frame.scalars, animation.palette);
    }
  }

  _advanceSimulationParticles() {
    if (!this.simulationParticles.length) return;
    const base = performance.now() * 0.00018;
    this.simulationParticles.forEach((particle) => {
      const points = particle.userData.streamlinePoints || [];
      if (points.length < 2) return;
      const t = (base + (particle.userData.streamlineOffset || 0)) % 1;
      const scaled = t * (points.length - 1);
      const index = Math.min(points.length - 2, Math.floor(scaled));
      particle.position.copy(points[index]).lerp(points[index + 1], scaled - index);
    });
  }

  _createSimulationLegend() {
    const host = this.container.parentElement || this.container;
    const legend = document.createElement("div");
    legend.className = "simulation-legend";
    legend.hidden = true;
    Object.assign(legend.style, {
      position: "absolute",
      left: "18px",
      bottom: "86px",
      minWidth: "190px",
      padding: "10px 12px",
      border: "1px solid rgba(73, 144, 255, 0.35)",
      borderRadius: "14px",
      background: "rgba(2, 10, 22, 0.78)",
      color: "#cfe5ff",
      font: "11px/1.35 ui-monospace, SFMono-Regular, Consolas, monospace",
      letterSpacing: "0.02em",
      boxShadow: "0 12px 34px rgba(0, 0, 0, 0.35)",
      pointerEvents: "none",
      zIndex: "7",
    });
    host.appendChild(legend);
    return legend;
  }

  _updateSimulationLegend(field = {}) {
    if (!this.simLegend) return;
    const name = field.label || field.name || field.quantity || field.field_type || "solver field";
    const unit = field.unit ? ` ${field.unit}` : "";
    const min = Number(field.min_value);
    const max = Number(field.max_value);
    const format = (value) => Number.isFinite(value) ? (Math.abs(value) >= 10000 ? value.toExponential(2) : value.toFixed(3)) : "--";
    this.simLegend.innerHTML = `
      <strong style="display:block; color:#ffffff; margin-bottom:6px;">${String(name).replace(/[<>&]/g, "")}</strong>
      <div style="height:8px; border-radius:999px; background:linear-gradient(90deg,#0028ff,#00d5ff,#22ff61,#ffea00,#ff2a00); margin-bottom:6px;"></div>
      <div style="display:flex; justify-content:space-between; gap:12px;">
        <span>${format(min)}${unit}</span>
        <span>${format(max)}${unit}</span>
      </div>
    `;
    this.simLegend.hidden = false;
  }

  _streamlinePointToVector(point) {
    if (Array.isArray(point) && point.length >= 3) {
      return new THREE.Vector3(Number(point[0]), Number(point[1]), Number(point[2]));
    }
    if (point && typeof point === "object") {
      return new THREE.Vector3(Number(point.x), Number(point.y), Number(point.z));
    }
    return null;
  }

  _manipulatorCommandFromEvent(detail = {}) {
    const mode = detail.mode || "translate";
    const objectId = detail.objectId || this.selectedId || "";
    const base = {
      objectId,
      object_id: objectId,
      shape_id: objectId,
      mode,
      axis: detail.axis || "",
      transform: detail.transform || detail.after || {},
      operation: detail.operation || {},
      copied: !!detail.copied,
    };
    if (["translate", "rotate", "scale"].includes(mode)) {
      return { type: "manipulator_transform", ...base };
    }
    if (mode === "extrude") {
      return { type: "manipulator_extrude", ...base, depth_mm: base.operation.depth_mm ?? base.operation.distance_mm ?? 0 };
    }
    if (mode === "fillet") {
      return { type: "manipulator_fillet", ...base, radius_mm: base.operation.radius_mm ?? 0 };
    }
    if (mode === "section") {
      return { type: "manipulator_section", ...base, offset_mm: base.operation.offset_mm ?? 0 };
    }
    if (mode === "dimension") {
      return { type: "manipulator_dimension", ...base, parameter: base.operation.parameter || "dimension_mm", value: base.operation.value_mm ?? 0, value_mm: base.operation.value_mm ?? 0 };
    }
    if (mode === "pattern") {
      return { type: "manipulator_pattern", ...base, count: base.operation.count ?? 1, spacing_mm: base.operation.spacing_mm ?? 0 };
    }
    return { type: "manipulator_transform", ...base };
  }

  _bboxToBox3(bbox) {
    if (!bbox?.min || !bbox?.max) return null;
    return new THREE.Box3(
      new THREE.Vector3(Number(bbox.min.x || 0), Number(bbox.min.y || 0), Number(bbox.min.z || 0)),
      new THREE.Vector3(Number(bbox.max.x || 0), Number(bbox.max.y || 0), Number(bbox.max.z || 0))
    );
  }

  _componentExplodeOffset(component, assemblyCenter, index = 0) {
    const box = this._bboxToBox3(component.bbox);
    const center = box?.getCenter(new THREE.Vector3()) || new THREE.Vector3(index * 18, 0, 0);
    const direction = center.clone().sub(assemblyCenter);
    if (direction.lengthSq() < 1e-6) {
      direction.set(Math.cos(index * 2.399), 0.2, Math.sin(index * 2.399));
    }
    return direction.normalize().multiplyScalar(this.assemblyExplodeFactor * 28);
  }

  _applyComponentTransform(group, component, assemblyCenter, index = 0) {
    const matrix = Array.isArray(component.transform) && component.transform.length === 16
      ? new THREE.Matrix4().fromArray(component.transform)
      : new THREE.Matrix4();
    const position = new THREE.Vector3();
    const quaternion = new THREE.Quaternion();
    const scale = new THREE.Vector3();
    matrix.decompose(position, quaternion, scale);
    position.add(this._componentExplodeOffset(component, assemblyCenter, index));
    group.position.copy(position);
    group.quaternion.copy(quaternion);
    group.scale.copy(scale);
  }

  _setComponentBoundingBox(component, assemblyCenter, index = 0) {
    this._removeComponentBoundingBox(component.id);
    const box = this._bboxToBox3(component.bbox);
    if (!box) return;
    const offset = this._componentExplodeOffset(component, assemblyCenter, index);
    box.translate(offset);
    const helper = new THREE.Box3Helper(box, new THREE.Color(0x75b6ff));
    helper.material.transparent = true;
    helper.material.opacity = 0.72;
    helper.userData.componentId = component.id;
    this.bboxRoot.add(helper);
    this.componentBboxMap.set(component.id, helper);
  }

  _removeComponentBoundingBox(componentId) {
    const helper = this.componentBboxMap.get(componentId);
    if (!helper) return;
    this.bboxRoot.remove(helper);
    helper.geometry?.dispose?.();
    helper.material?.dispose?.();
    this.componentBboxMap.delete(componentId);
  }

  _overlayColor(severity = "ok") {
    const level = String(severity || "ok").toLowerCase();
    if (level.includes("critical") || level.includes("fail")) return 0xff4f6d;
    if (level.includes("warning") || level.includes("touch")) return 0xffb454;
    return 0x55d7ff;
  }

  _addOverlayBox(bounds, severity = "ok", label = "") {
    const box = this._bboxToBox3(bounds);
    if (!box || box.isEmpty()) return;
    const color = this._overlayColor(severity);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const group = new THREE.Group();
    group.name = `overlay_box_${label || severity}`;

    const fill = new THREE.Mesh(
      new THREE.BoxGeometry(Math.max(size.x, 0.01), Math.max(size.y, 0.01), Math.max(size.z, 0.01)),
      new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: severity === "critical" ? 0.22 : 0.12,
        depthWrite: false
      })
    );
    fill.position.copy(center);

    const helper = new THREE.Box3Helper(box, new THREE.Color(color));
    helper.material.transparent = true;
    helper.material.opacity = 0.95;
    helper.material.depthWrite = false;
    group.add(fill, helper);
    this.interrogationRoot.add(group);
  }

  _addOverlayPoint(point, severity = "ok", label = "") {
    const color = this._overlayColor(severity);
    const sphere = new THREE.Mesh(
      new THREE.SphereGeometry(4.2, 18, 12),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.92, depthWrite: false })
    );
    sphere.position.set(Number(point.x || 0), Number(point.y || 0), Number(point.z || 0));
    sphere.name = `overlay_point_${label || severity}`;
    this.interrogationRoot.add(sphere);
  }

  _addOverlayLine(start, end, severity = "ok", label = "") {
    const color = this._overlayColor(severity);
    const geometry = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(Number(start.x || 0), Number(start.y || 0), Number(start.z || 0)),
      new THREE.Vector3(Number(end.x || 0), Number(end.y || 0), Number(end.z || 0))
    ]);
    const line = new THREE.Line(
      geometry,
      new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.95, depthWrite: false })
    );
    line.name = `overlay_line_${label || severity}`;
    this.interrogationRoot.add(line);
  }

  _addOverlayAxes(origin, length = 25) {
    const center = new THREE.Vector3(Number(origin.x || 0), Number(origin.y || 0), Number(origin.z || 0));
    const axis = new THREE.AxesHelper(Math.max(8, Number(length) || 25));
    axis.position.copy(center);
    axis.name = "overlay_principal_axes";
    this.interrogationRoot.add(axis);
  }

  _disposeObjectTree(object) {
    object.traverse?.((child) => {
      child.geometry?.dispose?.();
      if (Array.isArray(child.material)) {
        child.material.forEach((material) => material?.dispose?.());
      } else {
        child.material?.dispose?.();
      }
    });
  }

  _emitFrameStats() {
    this.fpsFrameCount += 1;
    const now = performance.now();
    const elapsed = now - this.fpsLastMs;
    if (elapsed < 500) return;
    const fps = Math.round((this.fpsFrameCount * 1000) / elapsed);
    this.fpsFrameCount = 0;
    this.fpsLastMs = now;
    this.dispatchEvent(new CustomEvent("frame-stats", {
      detail: {
        fps,
        camera: {
          x: this.camera.position.x,
          y: this.camera.position.y,
          z: this.camera.position.z
        }
      }
    }));
  }
}
