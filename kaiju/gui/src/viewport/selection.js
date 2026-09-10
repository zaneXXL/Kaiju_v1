import * as THREE from "three";

const SELECTION_MODES = new Set(["object", "body", "face", "edge", "vertex"]);

function findKaijuRoot(object) {
  let current = object;
  while (current) {
    if (current.userData?.isKaijuObject && current.userData.objectId) return current;
    current = current.parent;
  }
  return null;
}

function roundPoint(point) {
  return {
    x: Number(point.x.toFixed(3)),
    y: Number(point.y.toFixed(3)),
    z: Number(point.z.toFixed(3)),
  };
}

function worldVertex(mesh, vertexIndex) {
  const position = mesh.geometry?.attributes?.position;
  if (!position) return null;
  return new THREE.Vector3().fromBufferAttribute(position, vertexIndex).applyMatrix4(mesh.matrixWorld);
}

function nearestVertex(hit) {
  const mesh = hit.object?.userData?.mesh || hit.object;
  const geometry = mesh.geometry;
  const position = geometry?.attributes?.position;
  if (!position) return null;
  let best = null;
  let bestDistance = Infinity;
  for (let index = 0; index < position.count; index += 1) {
    const point = worldVertex(mesh, index);
    const distance = point.distanceTo(hit.point);
    if (distance < bestDistance) {
      best = { index, point, distance };
      bestDistance = distance;
    }
  }
  return best;
}

function faceEdge(hit) {
  const mesh = hit.object?.userData?.mesh || hit.object;
  const geometry = mesh.geometry;
  const index = geometry?.index;
  const faceIndex = hit.faceIndex ?? 0;
  const triStart = faceIndex * 3;
  const ids = [
    index ? index.getX(triStart) : triStart,
    index ? index.getX(triStart + 1) : triStart + 1,
    index ? index.getX(triStart + 2) : triStart + 2,
  ];
  const points = ids.map((id) => worldVertex(mesh, id)).filter(Boolean);
  if (points.length !== 3) return null;
  const edges = [
    [ids[0], ids[1], points[0], points[1]],
    [ids[1], ids[2], points[1], points[2]],
    [ids[2], ids[0], points[2], points[0]],
  ];
  let best = null;
  let bestDistance = Infinity;
  edges.forEach(([a, b, p0, p1]) => {
    const segment = p1.clone().sub(p0);
    const t = Math.max(0, Math.min(1, hit.point.clone().sub(p0).dot(segment) / Math.max(segment.lengthSq(), 1e-9)));
    const closest = p0.clone().add(segment.multiplyScalar(t));
    const distance = closest.distanceTo(hit.point);
    if (distance < bestDistance) {
      best = { vertices: [a, b], points: [p0, p1], distance };
      bestDistance = distance;
    }
  });
  return best;
}

export class SelectionController extends EventTarget {
  constructor(renderer, camera, getRoots) {
    super();
    this.renderer = renderer;
    this.camera = camera;
    this.getRoots = getRoots;
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.pointerDown = null;
    this.mode = "object";
    this.multiSelectIds = new Set();
    this.highlightRoot = new THREE.Group();
    this.highlightRoot.name = "KaijuSelectionHighlights";
    this.boxSelectElement = this._createBoxSelectElement();
    this.onPointerDown = this.onPointerDown.bind(this);
    this.onPointerMove = this.onPointerMove.bind(this);
    this.onPointerUp = this.onPointerUp.bind(this);
    this.onDoubleClick = this.onDoubleClick.bind(this);

    renderer.domElement.addEventListener("pointerdown", this.onPointerDown);
    renderer.domElement.addEventListener("pointermove", this.onPointerMove);
    renderer.domElement.addEventListener("pointerup", this.onPointerUp);
    renderer.domElement.addEventListener("dblclick", this.onDoubleClick);
  }

  onPointerDown(event) {
    this.pointerDown = { x: event.clientX, y: event.clientY, startedBox: false, ctrlKey: event.ctrlKey, shiftKey: event.shiftKey, altKey: event.altKey };
  }

  onPointerMove(event) {
    if (!this.pointerDown) return;
    const dx = Math.abs(event.clientX - this.pointerDown.x);
    const dy = Math.abs(event.clientY - this.pointerDown.y);
    if (dx <= 6 && dy <= 6) return;
    this.pointerDown.startedBox = true;
    const left = Math.min(this.pointerDown.x, event.clientX);
    const top = Math.min(this.pointerDown.y, event.clientY);
    this.boxSelectElement.hidden = false;
    this.boxSelectElement.style.left = `${left}px`;
    this.boxSelectElement.style.top = `${top}px`;
    this.boxSelectElement.style.width = `${dx}px`;
    this.boxSelectElement.style.height = `${dy}px`;
  }

  onPointerUp(event) {
    if (!this.pointerDown) return;
    const startedBox = this.pointerDown.startedBox;
    const pointerDown = this.pointerDown;
    this.pointerDown = null;
    this.boxSelectElement.hidden = true;
    if (startedBox) {
      this._dispatchBoxSelection(pointerDown, event);
      return;
    }

    const hit = this._raycast(event);
    const objectRoot = hit ? findKaijuRoot(hit.object) : null;
    const objectId = objectRoot?.userData?.objectId ?? null;
    if (event.ctrlKey && objectId) {
      if (this.multiSelectIds.has(objectId)) this.multiSelectIds.delete(objectId);
      else this.multiSelectIds.add(objectId);
    } else {
      this.multiSelectIds.clear();
      if (objectId) this.multiSelectIds.add(objectId);
    }

    const detail = this._selectionDetail(hit, objectRoot, event);
    this._renderHighlight(detail, objectRoot);
    this.dispatchEvent(new CustomEvent("select", { detail }));
  }

  onDoubleClick(event) {
    const hit = this._raycast(event);
    const objectRoot = hit ? findKaijuRoot(hit.object) : null;
    if (!objectRoot) return;
    const objectId = objectRoot.userData.objectId;
    this.multiSelectIds.clear();
    this.multiSelectIds.add(objectId);
    const detail = {
      objectId,
      mode: "body",
      body: true,
      multiSelect: false,
      selectionSet: [objectId],
      point: hit ? roundPoint(hit.point) : null,
      normal: null,
    };
    this._renderHighlight(detail, objectRoot);
    this.dispatchEvent(new CustomEvent("select", { detail }));
  }

  dispose() {
    this.renderer.domElement.removeEventListener("pointerdown", this.onPointerDown);
    this.renderer.domElement.removeEventListener("pointermove", this.onPointerMove);
    this.renderer.domElement.removeEventListener("pointerup", this.onPointerUp);
    this.renderer.domElement.removeEventListener("dblclick", this.onDoubleClick);
    this.clearHighlights();
    this.highlightRoot.removeFromParent();
    this.boxSelectElement.remove();
  }

  setMode(mode = "object") {
    this.mode = SELECTION_MODES.has(mode) ? mode : "object";
  }

  setHighlightScene(scene) {
    scene?.add(this.highlightRoot);
  }

  clearHighlights() {
    this.highlightRoot.children.forEach((child) => {
      child.geometry?.dispose?.();
      child.material?.dispose?.();
    });
    this.highlightRoot.clear();
  }

  clearMultiSelection() {
    this.multiSelectIds.clear();
    this.clearHighlights();
  }

  getMultiSelection() {
    return Array.from(this.multiSelectIds);
  }

  _raycast(event) {
    const bounds = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - bounds.left) / Math.max(bounds.width, 1)) * 2 - 1;
    this.pointer.y = -((event.clientY - bounds.top) / Math.max(bounds.height, 1)) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const intersections = this.raycaster.intersectObjects(this.getRoots(), true);
    return intersections.find((entry) => findKaijuRoot(entry.object));
  }

  _selectionDetail(hit, objectRoot, event) {
    const objectId = objectRoot?.userData?.objectId ?? null;
    const mode = event.altKey && this.mode === "edge" ? "loop" : event.shiftKey && this.mode === "edge" ? "chain" : this.mode;
    const detail = {
      objectId,
      mode,
      faceIndex: null,
      vertex: null,
      edge: null,
      body: mode === "body" || mode === "object",
      multiSelect: event.ctrlKey,
      selectionSet: Array.from(this.multiSelectIds),
      point: hit ? roundPoint(hit.point) : null,
      normal: hit?.face?.normal ? roundPoint(hit.face.normal.clone().transformDirection(hit.object.matrixWorld).normalize()) : null,
    };
    if (!hit || !objectRoot) return detail;
    if (this.mode === "face") {
      detail.faceIndex = hit.faceIndex ?? null;
      detail.body = false;
    } else if (this.mode === "vertex") {
      const vertex = nearestVertex({ ...hit, object: objectRoot });
      detail.vertex = vertex ? { index: vertex.index, point: roundPoint(vertex.point), distance_mm: vertex.distance } : null;
      detail.body = false;
    } else if (this.mode === "edge") {
      const edge = faceEdge({ ...hit, object: objectRoot });
      detail.edge = edge ? { vertices: edge.vertices, points: edge.points.map(roundPoint), distance_mm: edge.distance, loop: event.altKey, chain: event.shiftKey } : null;
      detail.body = false;
    }
    return detail;
  }

  _renderHighlight(detail, objectRoot) {
    this.clearHighlights();
    if (!detail?.objectId || !objectRoot) return;
    if (detail.vertex?.point) {
      const dot = new THREE.Mesh(
        new THREE.SphereGeometry(3, 16, 12),
        new THREE.MeshBasicMaterial({ color: 0x60a5fa, depthTest: false, depthWrite: false })
      );
      dot.position.copy(new THREE.Vector3(detail.vertex.point.x, detail.vertex.point.y, detail.vertex.point.z));
      this.highlightRoot.add(dot);
    }
    if (detail.edge?.points?.length === 2) {
      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(detail.edge.points.map((point) => new THREE.Vector3(point.x, point.y, point.z))),
        new THREE.LineBasicMaterial({ color: 0x60a5fa, linewidth: 2, depthTest: false, depthWrite: false })
      );
      this.highlightRoot.add(line);
    }
    if (detail.faceIndex != null && detail.point) {
      const normal = new THREE.Vector3(detail.normal?.x || 0, detail.normal?.y || 1, detail.normal?.z || 0).normalize();
      const origin = new THREE.Vector3(detail.point.x, detail.point.y, detail.point.z);
      const arrow = new THREE.ArrowHelper(normal, origin, 24, 0x60a5fa, 8, 4);
      this.highlightRoot.add(arrow);
    }
  }

  _dispatchBoxSelection(start, endEvent) {
    const rect = {
      left: Math.min(start.x, endEvent.clientX),
      right: Math.max(start.x, endEvent.clientX),
      top: Math.min(start.y, endEvent.clientY),
      bottom: Math.max(start.y, endEvent.clientY),
    };
    const selected = [];
    const roots = this.getRoots();
    const width = this.renderer.domElement.clientWidth || 1;
    const height = this.renderer.domElement.clientHeight || 1;
    roots.forEach((root) => {
      const box = new THREE.Box3().setFromObject(root);
      if (box.isEmpty()) return;
      const center = box.getCenter(new THREE.Vector3()).project(this.camera);
      const x = (center.x * 0.5 + 0.5) * width + this.renderer.domElement.getBoundingClientRect().left;
      const y = (-center.y * 0.5 + 0.5) * height + this.renderer.domElement.getBoundingClientRect().top;
      if (x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom) {
        const id = root.userData?.objectId;
        if (id) selected.push(id);
      }
    });
    this.multiSelectIds = new Set(start.ctrlKey ? [...this.multiSelectIds, ...selected] : selected);
    this.dispatchEvent(new CustomEvent("select", {
      detail: {
        objectId: selected.at(-1) || null,
        mode: "box",
        box: rect,
        multiSelect: start.ctrlKey,
        selectionSet: Array.from(this.multiSelectIds),
        point: null,
        normal: null,
      },
    }));
  }

  _createBoxSelectElement() {
    const element = document.createElement("div");
    element.className = "selection-box";
    element.hidden = true;
    document.body.appendChild(element);
    return element;
  }
}
