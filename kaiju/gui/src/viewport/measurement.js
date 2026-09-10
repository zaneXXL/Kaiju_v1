import * as THREE from "three";

function toVector3(value) {
  if (value instanceof THREE.Vector3) return value.clone();
  if (Array.isArray(value)) return new THREE.Vector3(Number(value[0] || 0), Number(value[1] || 0), Number(value[2] || 0));
  return new THREE.Vector3(Number(value?.x || 0), Number(value?.y || 0), Number(value?.z || 0));
}

function format(value, suffix = "mm", digits = 2) {
  const number = Number(value);
  return `${Number.isFinite(number) ? number.toFixed(digits) : "0.00"} ${suffix}`;
}

export function pointDistance(a, b) {
  return toVector3(a).distanceTo(toVector3(b));
}

export function angleBetweenVectors(a, b) {
  const av = toVector3(a).normalize();
  const bv = toVector3(b).normalize();
  const dot = Math.max(-1, Math.min(1, av.dot(bv)));
  return THREE.MathUtils.radToDeg(Math.acos(dot));
}

export function triangleArea(a, b, c) {
  const ab = toVector3(b).sub(toVector3(a));
  const ac = toVector3(c).sub(toVector3(a));
  return ab.cross(ac).length() * 0.5;
}

export function estimateRadiusFromBounds(bounds) {
  const min = toVector3(bounds?.min);
  const max = toVector3(bounds?.max);
  const size = max.sub(min);
  const sorted = [Math.abs(size.x), Math.abs(size.y), Math.abs(size.z)].sort((a, b) => a - b);
  return (sorted[0] + sorted[1]) * 0.25;
}

export class MeasurementController extends EventTarget {
  constructor({ scene, camera, renderer }) {
    super();
    this.scene = scene;
    this.camera = camera;
    this.renderer = renderer;
    this.annotations = [];
    this.root = new THREE.Group();
    this.root.name = "KaijuMeasurements";
    this.scene.add(this.root);
    this.overlay = document.createElement("div");
    this.overlay.className = "measurement-overlay";
    this.renderer.domElement.parentElement?.appendChild(this.overlay);
  }

  addPointDistance(pointA, pointB, label = "") {
    const a = toVector3(pointA);
    const b = toVector3(pointB);
    const distance = pointDistance(a, b);
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([a, b]),
      new THREE.LineBasicMaterial({
        color: 0x61b9ff,
        transparent: true,
        opacity: 0.88,
        depthTest: false,
        depthWrite: false,
      })
    );
    line.renderOrder = 990;
    this.root.add(line);
    const annotation = {
      id: `measure_${Date.now()}_${this.annotations.length}`,
      kind: "distance",
      value: distance,
      label: label || format(distance),
      points: [a.toArray(), b.toArray()],
      object: line,
    };
    this.annotations.push(annotation);
    this._renderOverlay();
    this.dispatchEvent(new CustomEvent("measurement", { detail: annotation }));
    return annotation;
  }

  measureObject(objectId, object, metadata = {}) {
    if (!object) return null;
    const box = new THREE.Box3().setFromObject(object);
    if (box.isEmpty()) return null;
    const min = box.min.clone();
    const max = box.max.clone();
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const diagonal = min.distanceTo(max);
    const volume = Number(metadata.volumeCubicMm ?? metadata.volume_cubic_mm ?? (size.x * size.y * size.z));
    const radius = estimateRadiusFromBounds({ min, max });
    const annotation = this.addPointDistance(min, max, `Diag ${format(diagonal)}`);
    annotation.objectId = objectId;
    annotation.summary = {
      diagonal_mm: diagonal,
      width_mm: size.x,
      height_mm: size.y,
      depth_mm: size.z,
      radius_estimate_mm: radius,
      diameter_estimate_mm: radius * 2,
      volume_cubic_mm: volume,
      center: { x: center.x, y: center.y, z: center.z },
    };
    this.dispatchEvent(new CustomEvent("measurement", { detail: annotation }));
    return annotation;
  }

  measureFace(object, faceIndex) {
    const mesh = object?.userData?.mesh;
    const geometry = mesh?.geometry;
    const position = geometry?.attributes?.position;
    const index = geometry?.index;
    if (!position || faceIndex == null) return null;
    const readVertex = (vertexIndex) => new THREE.Vector3().fromBufferAttribute(position, vertexIndex).applyMatrix4(mesh.matrixWorld);
    const triStart = Number(faceIndex) * 3;
    const ia = index ? index.getX(triStart) : triStart;
    const ib = index ? index.getX(triStart + 1) : triStart + 1;
    const ic = index ? index.getX(triStart + 2) : triStart + 2;
    const a = readVertex(ia);
    const b = readVertex(ib);
    const c = readVertex(ic);
    const area = triangleArea(a, b, c);
    const annotation = this.addPointDistance(a, b, `Edge ${format(a.distanceTo(b))}`);
    annotation.kind = "face";
    annotation.summary = {
      face_index: faceIndex,
      area_mm2: area,
      edge_ab_mm: a.distanceTo(b),
      edge_bc_mm: b.distanceTo(c),
      edge_ca_mm: c.distanceTo(a),
    };
    this.dispatchEvent(new CustomEvent("measurement", { detail: annotation }));
    return annotation;
  }

  clear() {
    this.annotations.forEach((annotation) => {
      annotation.object?.geometry?.dispose?.();
      annotation.object?.material?.dispose?.();
      annotation.object?.removeFromParent?.();
    });
    this.annotations = [];
    this._renderOverlay();
  }

  dispose() {
    this.clear();
    this.root.removeFromParent();
    this.overlay.remove();
  }

  _renderOverlay() {
    this.overlay.innerHTML = this.annotations.slice(-6).map((annotation) => `
      <article>
        <strong>${annotation.label}</strong>
        <span>${annotation.kind}${annotation.objectId ? ` - ${annotation.objectId}` : ""}</span>
      </article>
    `).join("");
  }
}
