import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { createShapeObject, disposeShapeObject, setShapeSelection, updateShapeObject } from "./mesh-loader.js";
import { SelectionController } from "./selection.js";
import { createViewGizmo } from "./gizmo.js";

export class KaijuScene extends EventTarget {
  constructor(container, options = {}) {
    super();
    this.container = container;
    this.theme = options.theme ?? "light";
    this.objectRoot = new THREE.Group();
    this.objectMap = new Map();
    this.selectedId = null;
    this.gridVisible = true;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.1, 8000);
    this.camera.position.set(210, 160, 210);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: "high-performance"
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.maxDistance = 2400;
    this.controls.minDistance = 25;
    this.controls.target.set(0, 20, 0);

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

    this.grid = new THREE.GridHelper(900, 90, 0x8ba4bd, 0xcfdbe8);
    this.grid.position.y = -0.5;
    this.objectRoot.add(this.grid);

    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(1200, 1200),
      new THREE.ShadowMaterial({ opacity: 0.08 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -1;
    floor.receiveShadow = true;
    this.objectRoot.add(floor);

    this.scene.add(this.objectRoot);

    this.selection = new SelectionController(this.renderer, this.camera, () => Array.from(this.objectMap.values()).map((entry) => entry.group));
    this.selection.addEventListener("select", (event) => {
      this.selectShape(event.detail.objectId ?? null);
      options.onSelect?.(event.detail);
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
    }
  }

  selectShape(objectId) {
    this.selectedId = objectId;
    for (const [id, entry] of this.objectMap.entries()) {
      setShapeSelection(entry.group, id === objectId, this.theme);
    }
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
    this.controls.update();
  }

  toggleGrid() {
    this.gridVisible = !this.gridVisible;
    this.grid.visible = this.gridVisible;
    return this.gridVisible;
  }

  updateTheme(theme) {
    this.theme = theme;
    const isDark = theme === "dark";
    this.renderer.setClearColor(isDark ? 0x0c1725 : 0xeaf1f8, 1);
    this.scene.background = new THREE.Color(isDark ? 0x0c1725 : 0xeaf1f8);
    const materials = Array.isArray(this.grid.material) ? this.grid.material : [this.grid.material];
    materials.forEach((material, index) => {
      material.color = new THREE.Color(index === 0 ? (isDark ? 0x294264 : 0x8fa8c1) : (isDark ? 0x21364f : 0xc6d5e4));
      material.opacity = isDark ? 0.3 : 0.46;
      material.transparent = true;
    });
    for (const [id, entry] of this.objectMap.entries()) {
      setShapeSelection(entry.group, id === this.selectedId, theme);
    }
  }

  getSceneStats() {
    let triangleCount = 0;
    this.objectMap.forEach((entry) => {
      const geometry = entry.group.userData.mesh?.geometry;
      if (geometry?.index) {
        triangleCount += geometry.index.count / 3;
      }
    });
    return {
      objectCount: this.objectMap.size,
      triangleCount
    };
  }

  dispose() {
    window.cancelAnimationFrame(this.rafId);
    this.resizeObserver.disconnect();
    this.selection.dispose();
    this.gizmo.destroy();
    this.objectMap.forEach((entry) => disposeShapeObject(entry.group));
    this.objectMap.clear();
    this.controls.dispose();
    this.renderer.dispose();
  }

  animate() {
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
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
}
