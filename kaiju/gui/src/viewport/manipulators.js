import * as THREE from "three";

export const MANIPULATOR_MODES = ["select", "translate", "rotate", "scale", "measure", "dimension", "section", "extrude", "fillet", "pattern"];

const AXES = {
  x: { vector: new THREE.Vector3(1, 0, 0), color: 0xff4b42, label: "X" },
  y: { vector: new THREE.Vector3(0, 1, 0), color: 0x3fdc83, label: "Y" },
  z: { vector: new THREE.Vector3(0, 0, 1), color: 0x42a5ff, label: "Z" },
};

function makeHandleMaterial(color, opacity = 0.92) {
  return new THREE.MeshBasicMaterial({
    color,
    transparent: true,
    opacity,
    depthTest: false,
    depthWrite: false,
  });
}

function makeLineMaterial(color, opacity = 0.9) {
  return new THREE.LineBasicMaterial({
    color,
    transparent: true,
    opacity,
    depthTest: false,
    depthWrite: false,
  });
}

function markHandle(object, data) {
  object.userData = { ...object.userData, isManipulatorHandle: true, ...data };
  object.traverse?.((child) => {
    child.userData = { ...child.userData, isManipulatorHandle: true, ...data };
  });
  return object;
}

function axisRotation(axis) {
  const quaternion = new THREE.Quaternion();
  if (axis === "x") quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), AXES.x.vector);
  if (axis === "z") quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), AXES.z.vector);
  return quaternion;
}

function snapValue(value, step) {
  const safeStep = Math.max(Number(step) || 0, 1e-9);
  return Math.round(value / safeStep) * safeStep;
}

function formatMetric(value, suffix = "mm") {
  const number = Number(value);
  return `${Number.isFinite(number) ? number.toFixed(2) : "0.00"} ${suffix}`;
}

export class ManipulatorController extends EventTarget {
  constructor({ scene, camera, renderer, controls, getObject }) {
    super();
    this.scene = scene;
    this.camera = camera;
    this.renderer = renderer;
    this.controls = controls;
    this.getObject = getObject;
    this.mode = "select";
    this.selectedId = null;
    this.targetGroup = null;
    this.snapEnabled = true;
    this.gridSpacing = 5;
    this.angleSnapDeg = 15;
    this.drag = null;
    this.undoStack = [];
    this.redoStack = [];
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();

    this.root = new THREE.Group();
    this.root.name = "KaijuManipulators";
    this.root.visible = false;
    this.root.renderOrder = 999;
    this.scene.add(this.root);

    this.constraintRoot = new THREE.Group();
    this.root.add(this.constraintRoot);
    this._buildHandles();
    this._createReadout();

    this.onPointerDown = this.onPointerDown.bind(this);
    this.onPointerMove = this.onPointerMove.bind(this);
    this.onPointerUp = this.onPointerUp.bind(this);
    renderer.domElement.addEventListener("pointerdown", this.onPointerDown);
    renderer.domElement.addEventListener("pointermove", this.onPointerMove);
    window.addEventListener("pointerup", this.onPointerUp);
  }

  setMode(mode = "select") {
    this.mode = MANIPULATOR_MODES.includes(mode) ? mode : "select";
    this._syncVisibility();
    this.dispatchEvent(new CustomEvent("modechange", { detail: { mode: this.mode } }));
  }

  setSelection(objectId = null) {
    this.selectedId = objectId;
    this.targetGroup = objectId ? this.getObject?.(objectId) : null;
    this._syncVisibility();
    this.update();
  }

  setSnapSettings({ enabled, gridSpacing, angleSnapDeg } = {}) {
    if (typeof enabled === "boolean") this.snapEnabled = enabled;
    if (Number.isFinite(Number(gridSpacing))) this.gridSpacing = Math.max(0.1, Number(gridSpacing));
    if (Number.isFinite(Number(angleSnapDeg))) this.angleSnapDeg = Math.max(1, Number(angleSnapDeg));
  }

  update() {
    if (!this.targetGroup || !this.root.visible) return;
    const box = new THREE.Box3().setFromObject(this.targetGroup);
    if (box.isEmpty()) return;
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const distance = Math.max(this.camera.position.distanceTo(center), 1);
    const scale = Math.max(size.length() * 0.018, distance * 0.045, 10);
    this.root.position.copy(center);
    this.root.scale.setScalar(scale / 60);
    this.constraintRoot.scale.setScalar(1 / Math.max(this.root.scale.x, 1e-6));
  }

  undo() {
    const entry = this.undoStack.pop();
    if (!entry) return false;
    this._applyTransform(entry.objectId, entry.before);
    this.redoStack.push(entry);
    this.dispatchEvent(new CustomEvent("transformcommit", { detail: { ...entry, undo: true, transform: entry.before } }));
    return true;
  }

  redo() {
    const entry = this.redoStack.pop();
    if (!entry) return false;
    this._applyTransform(entry.objectId, entry.after);
    this.undoStack.push(entry);
    this.dispatchEvent(new CustomEvent("transformcommit", { detail: { ...entry, redo: true, transform: entry.after } }));
    return true;
  }

  dispose() {
    this.renderer.domElement.removeEventListener("pointerdown", this.onPointerDown);
    this.renderer.domElement.removeEventListener("pointermove", this.onPointerMove);
    window.removeEventListener("pointerup", this.onPointerUp);
    this.root.traverse((object) => {
      object.geometry?.dispose?.();
      if (Array.isArray(object.material)) object.material.forEach((material) => material.dispose?.());
      else object.material?.dispose?.();
    });
    this.root.removeFromParent();
    this.readout?.remove();
  }

  onPointerDown(event) {
    if (!this.root.visible || !this.targetGroup || event.button !== 0) return;
    const hit = this._pickHandle(event);
    if (!hit) return;

    event.preventDefault();
    event.stopPropagation();
    this.controls.enabled = false;
    const handle = hit.object.userData;
    const before = this._captureTransform(this.targetGroup);
    this.drag = {
      objectId: this.selectedId,
      group: this.targetGroup,
      mode: handle.mode || this.mode,
      axis: handle.axis || "x",
      handle: handle.handle || "axis",
      startX: event.clientX,
      startY: event.clientY,
      before,
      startPosition: this.targetGroup.position.clone(),
      startQuaternion: this.targetGroup.quaternion.clone(),
      startScale: this.targetGroup.scale.clone(),
      ctrlKey: event.ctrlKey,
      shiftKey: event.shiftKey,
      altKey: event.altKey,
    };
    this._showConstraintLine(this.drag.axis);
    this._showReadout(event.clientX, event.clientY, `${this.drag.mode.toUpperCase()} ${this.drag.axis.toUpperCase()}`);
    this.dispatchEvent(new CustomEvent("transformstart", { detail: { objectId: this.selectedId, mode: this.drag.mode, axis: this.drag.axis } }));
  }

  onPointerMove(event) {
    if (!this.drag) return;
    event.preventDefault();
    const dx = event.clientX - this.drag.startX;
    const dy = event.clientY - this.drag.startY;
    const dragScale = Math.max(this.camera.position.distanceTo(this.root.position) * 0.0025, 0.2);
    const axis = AXES[this.drag.axis]?.vector || AXES.x.vector;
    let label = "";

    if (this.drag.mode === "translate" || this.drag.mode === "extrude" || this.drag.mode === "section") {
      let amount = (dx - dy) * dragScale;
      if (this.snapEnabled || this.drag.ctrlKey) amount = snapValue(amount, this.gridSpacing);
      this.drag.group.position.copy(this.drag.startPosition).add(axis.clone().multiplyScalar(amount));
      label = formatMetric(amount);
      this.drag.operation = { distance_mm: amount, depth_mm: amount, offset_mm: amount, axis: this.drag.axis };
      if (this.drag.mode === "extrude") this._emitTransientCommand("manipulator_extrude", { depth_mm: amount });
      if (this.drag.mode === "section") this._emitTransientCommand("manipulator_section", { offset_mm: amount, axis: this.drag.axis });
    } else if (this.drag.mode === "rotate") {
      let angle = (dx + dy) * 0.01;
      if (this.snapEnabled || this.drag.ctrlKey) angle = THREE.MathUtils.degToRad(snapValue(THREE.MathUtils.radToDeg(angle), this.angleSnapDeg));
      this.drag.group.quaternion.copy(this.drag.startQuaternion);
      this.drag.group.quaternion.premultiply(new THREE.Quaternion().setFromAxisAngle(axis, angle));
      label = `${THREE.MathUtils.radToDeg(angle).toFixed(1)} deg`;
      this.drag.operation = { angle_deg: THREE.MathUtils.radToDeg(angle), axis: this.drag.axis };
    } else if (this.drag.mode === "scale") {
      let delta = 1 + (dx - dy) * 0.006;
      delta = Math.max(0.05, delta);
      if (this.snapEnabled || this.drag.ctrlKey) delta = snapValue(delta, 0.05);
      this.drag.group.scale.copy(this.drag.startScale);
      if (this.drag.handle === "uniform") {
        this.drag.group.scale.multiplyScalar(delta);
      } else {
        this.drag.group.scale[this.drag.axis] = this.drag.startScale[this.drag.axis] * delta;
      }
      label = `${delta.toFixed(2)}x`;
      this.drag.operation = { scale_factor: delta, axis: this.drag.handle === "uniform" ? "uniform" : this.drag.axis };
    } else if (this.drag.mode === "measure" || this.drag.mode === "dimension") {
      let value = Math.abs(dx - dy) * dragScale;
      if (this.snapEnabled || this.drag.ctrlKey) value = snapValue(value, this.gridSpacing);
      label = formatMetric(value);
      this.drag.operation = { value_mm: value, parameter: "dimension_mm" };
    } else if (this.drag.mode === "fillet") {
      let radius = Math.max(0, (dx - dy) * dragScale * 0.25);
      if (this.snapEnabled || this.drag.ctrlKey) radius = snapValue(radius, Math.max(0.25, this.gridSpacing * 0.1));
      label = `R ${formatMetric(radius)}`;
      this.drag.operation = { radius_mm: radius, axis: this.drag.axis };
      this._emitTransientCommand("manipulator_fillet", { radius_mm: radius });
    } else if (this.drag.mode === "pattern") {
      const count = Math.max(1, Math.round(Math.abs(dx) / 24) + 1);
      const spacing = this.snapEnabled ? snapValue(Math.max(1, Math.abs(dx) * dragScale * 0.25), this.gridSpacing) : Math.max(1, Math.abs(dx) * dragScale * 0.25);
      label = `${count} x ${formatMetric(spacing)}`;
      this.drag.operation = { count, spacing_mm: spacing, axis: this.drag.axis };
      this._emitTransientCommand("manipulator_pattern", { count, spacing_mm: spacing, axis: this.drag.axis });
    }

    this._showReadout(event.clientX, event.clientY, label);
    this.update();
    this.dispatchEvent(new CustomEvent("transformchange", {
      detail: {
        objectId: this.drag.objectId,
        mode: this.drag.mode,
        axis: this.drag.axis,
        label,
        transform: this._captureTransform(this.drag.group),
      },
    }));
  }

  onPointerUp() {
    if (!this.drag) return;
    const entry = {
      objectId: this.drag.objectId,
      mode: this.drag.mode,
      axis: this.drag.axis,
      before: this.drag.before,
      after: this._captureTransform(this.drag.group),
      transform: this._captureTransform(this.drag.group),
      operation: this.drag.operation || {},
      copied: this.drag.altKey,
    };
    this.undoStack.push(entry);
    if (this.undoStack.length > 64) this.undoStack.shift();
    this.redoStack = [];
    this.controls.enabled = true;
    this.drag = null;
    this.constraintRoot.clear();
    this._hideReadout();
    this.update();
    this.dispatchEvent(new CustomEvent("transformcommit", { detail: entry }));
  }

  _buildHandles() {
    this.handleGroups = {
      translate: new THREE.Group(),
      rotate: new THREE.Group(),
      scale: new THREE.Group(),
      measure: new THREE.Group(),
      dimension: new THREE.Group(),
      section: new THREE.Group(),
      extrude: new THREE.Group(),
      fillet: new THREE.Group(),
      pattern: new THREE.Group(),
    };
    Object.values(this.handleGroups).forEach((group) => this.root.add(group));
    this._buildTranslateHandles();
    this._buildRotateHandles();
    this._buildScaleHandles();
    this._buildMeasureHandles();
    const dimensionClone = this.handleGroups.measure.clone(true);
    dimensionClone.traverse((child) => {
      if (child.userData?.isManipulatorHandle) child.userData.mode = "dimension";
    });
    this.handleGroups.dimension.add(dimensionClone);
    this._buildSectionHandles();
    this._buildExtrudeHandles();
    this._buildFilletHandles();
    this._buildPatternHandles();
  }

  _buildTranslateHandles() {
    Object.entries(AXES).forEach(([axis, config]) => {
      const group = new THREE.Group();
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(1.4, 1.4, 48, 12), makeHandleMaterial(config.color));
      shaft.position.y = 24;
      const cone = new THREE.Mesh(new THREE.ConeGeometry(4.2, 12, 18), makeHandleMaterial(config.color));
      cone.position.y = 54;
      group.add(shaft, cone);
      group.quaternion.copy(axisRotation(axis));
      markHandle(group, { mode: "translate", axis, handle: "axis" });
      this.handleGroups.translate.add(group);
    });

    [
      ["xy", 0x68d5ff, new THREE.Vector3(11, 11, 0), "z"],
      ["xz", 0x9bc3ff, new THREE.Vector3(11, 0, 11), "y"],
      ["yz", 0x7ef0b6, new THREE.Vector3(0, 11, 11), "x"],
    ].forEach(([plane, color, position, axis]) => {
      const square = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), makeHandleMaterial(color, 0.36));
      square.position.copy(position);
      if (plane === "xz") square.rotation.x = -Math.PI / 2;
      if (plane === "yz") square.rotation.y = Math.PI / 2;
      markHandle(square, { mode: "translate", axis, handle: plane });
      this.handleGroups.translate.add(square);
    });
  }

  _buildRotateHandles() {
    Object.entries(AXES).forEach(([axis, config]) => {
      const ring = new THREE.Mesh(new THREE.TorusGeometry(38, 1.1, 10, 96), makeHandleMaterial(config.color, 0.78));
      if (axis === "x") ring.rotation.y = Math.PI / 2;
      if (axis === "y") ring.rotation.x = Math.PI / 2;
      markHandle(ring, { mode: "rotate", axis, handle: "ring" });
      this.handleGroups.rotate.add(ring);
    });
  }

  _buildScaleHandles() {
    Object.entries(AXES).forEach(([axis, config]) => {
      const group = new THREE.Group();
      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 48, 0)]),
        makeLineMaterial(config.color)
      );
      const cube = new THREE.Mesh(new THREE.BoxGeometry(8, 8, 8), makeHandleMaterial(config.color));
      cube.position.y = 52;
      group.add(line, cube);
      group.quaternion.copy(axisRotation(axis));
      markHandle(group, { mode: "scale", axis, handle: "axis" });
      this.handleGroups.scale.add(group);
    });
    const center = new THREE.Mesh(new THREE.BoxGeometry(11, 11, 11), makeHandleMaterial(0xffffff, 0.82));
    markHandle(center, { mode: "scale", axis: "x", handle: "uniform" });
    this.handleGroups.scale.add(center);
  }

  _buildMeasureHandles() {
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-42, -42, 0), new THREE.Vector3(42, -42, 0)]),
      makeLineMaterial(0x61b9ff)
    );
    const left = new THREE.Mesh(new THREE.SphereGeometry(3.2, 16, 10), makeHandleMaterial(0x61b9ff));
    const right = left.clone();
    left.position.set(-42, -42, 0);
    right.position.set(42, -42, 0);
    markHandle(line, { mode: "measure", axis: "x", handle: "dimension" });
    this.handleGroups.measure.add(line, left, right);
  }

  _buildSectionHandles() {
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(86, 86), makeHandleMaterial(0xffdf66, 0.22));
    const arrow = new THREE.Mesh(new THREE.ConeGeometry(5, 14, 18), makeHandleMaterial(0xffdf66, 0.92));
    arrow.position.z = 44;
    arrow.rotation.x = Math.PI / 2;
    markHandle(plane, { mode: "section", axis: "z", handle: "plane" });
    markHandle(arrow, { mode: "section", axis: "z", handle: "axis" });
    this.handleGroups.section.add(plane, arrow);
  }

  _buildExtrudeHandles() {
    const group = new THREE.Group();
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(1.8, 1.8, 48, 12), makeHandleMaterial(0xff8a2a));
    shaft.position.y = 24;
    const cone = new THREE.Mesh(new THREE.ConeGeometry(5, 14, 18), makeHandleMaterial(0xff8a2a));
    cone.position.y = 55;
    group.add(shaft, cone);
    markHandle(group, { mode: "extrude", axis: "y", handle: "face-normal" });
    this.handleGroups.extrude.add(group);
  }

  _buildFilletHandles() {
    const arc = new THREE.Mesh(new THREE.TorusGeometry(34, 1.5, 12, 64, Math.PI * 1.55), makeHandleMaterial(0xa855f7, 0.9));
    markHandle(arc, { mode: "fillet", axis: "x", handle: "radius" });
    this.handleGroups.fillet.add(arc);
  }

  _buildPatternHandles() {
    for (let i = 0; i < 7; i += 1) {
      const dot = new THREE.Mesh(new THREE.SphereGeometry(2.8, 12, 8), makeHandleMaterial(0x7dd3fc, 0.82));
      dot.position.set((i - 3) * 13, 0, 0);
      markHandle(dot, { mode: "pattern", axis: "x", handle: "count" });
      this.handleGroups.pattern.add(dot);
    }
  }

  _syncVisibility() {
    const active = !!this.selectedId && !!this.targetGroup && this.mode !== "select";
    this.root.visible = active;
    Object.entries(this.handleGroups).forEach(([mode, group]) => {
      group.visible = active && mode === this.mode;
    });
    this._hideReadout();
  }

  _pickHandle(event) {
    const bounds = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - bounds.left) / Math.max(bounds.width, 1)) * 2 - 1;
    this.pointer.y = -((event.clientY - bounds.top) / Math.max(bounds.height, 1)) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const activeGroup = this.handleGroups[this.mode];
    const hits = this.raycaster.intersectObjects(activeGroup?.children || [], true);
    return hits.find((hit) => hit.object.userData?.isManipulatorHandle);
  }

  _captureTransform(group) {
    group.updateMatrix();
    return {
      position: group.position.toArray(),
      quaternion: group.quaternion.toArray(),
      scale: group.scale.toArray(),
      matrix: group.matrix.toArray(),
    };
  }

  _applyTransform(objectId, transform) {
    const group = this.getObject?.(objectId);
    if (!group || !transform) return;
    group.position.fromArray(transform.position || [0, 0, 0]);
    group.quaternion.fromArray(transform.quaternion || [0, 0, 0, 1]);
    group.scale.fromArray(transform.scale || [1, 1, 1]);
    group.updateMatrixWorld(true);
    this.update();
  }

  _showConstraintLine(axisName) {
    this.constraintRoot.clear();
    const axis = AXES[axisName] || AXES.x;
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([
        axis.vector.clone().multiplyScalar(-180),
        axis.vector.clone().multiplyScalar(180),
      ]),
      makeLineMaterial(axis.color, 0.35)
    );
    line.renderOrder = 998;
    this.constraintRoot.add(line);
  }

  _createReadout() {
    this.readout = document.createElement("div");
    this.readout.className = "manipulator-readout";
    this.readout.hidden = true;
    this.renderer.domElement.parentElement?.appendChild(this.readout);
  }

  _showReadout(x, y, label) {
    if (!this.readout) return;
    this.readout.hidden = false;
    this.readout.textContent = label;
    this.readout.style.transform = `translate(${x + 14}px, ${y + 12}px)`;
  }

  _hideReadout() {
    if (this.readout) this.readout.hidden = true;
  }

  _emitTransientCommand(type, payload = {}) {
    this.dispatchEvent(new CustomEvent("transientcommand", {
      detail: {
        type,
        objectId: this.selectedId,
        selection: { objectId: this.selectedId },
        ...payload,
      },
    }));
  }
}
