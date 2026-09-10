import * as THREE from "three";

function buildGeometry(mesh) {
  const geometry = new THREE.BufferGeometry();
  const vertices = Array.isArray(mesh?.vertices) ? mesh.vertices : [];
  const faces = Array.isArray(mesh?.faces) ? mesh.faces : [];
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  geometry.setIndex(faces);
  geometry.computeVertexNormals();
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
  return geometry;
}

export const globalClippingPlanes = [];

export const SCALAR_PALETTES = {
  viridis: [[0.267, 0.005, 0.329], [0.283, 0.141, 0.458], [0.254, 0.265, 0.530], [0.207, 0.372, 0.553], [0.164, 0.471, 0.558], [0.128, 0.567, 0.551], [0.135, 0.659, 0.518], [0.267, 0.749, 0.441], [0.478, 0.821, 0.318], [0.741, 0.873, 0.150]],
  rainbow: [[0.2, 0.2, 1.0], [0.0, 0.8, 1.0], [0.0, 0.9, 0.2], [1.0, 0.9, 0.0], [1.0, 0.25, 0.0]],
  thermal: [[0.05, 0.04, 0.12], [0.25, 0.05, 0.35], [0.75, 0.08, 0.16], [1.0, 0.48, 0.04], [1.0, 0.92, 0.35]]
};

export function scalarToColor(value, palette = "viridis") {
  const stops = SCALAR_PALETTES[palette] ?? SCALAR_PALETTES.viridis;
  const t = Math.max(0, Math.min(1, Number(value) || 0));
  const scaled = t * (stops.length - 1);
  const index = Math.min(stops.length - 2, Math.floor(scaled));
  const local = scaled - index;
  const a = stops[index];
  const b = stops[index + 1];
  return new THREE.Color(
    a[0] + (b[0] - a[0]) * local,
    a[1] + (b[1] - a[1]) * local,
    a[2] + (b[2] - a[2]) * local
  );
}

export function applyScalarColors(geometry, scalars = [], palette = "viridis") {
  const positions = geometry.getAttribute("position");
  const count = positions?.count ?? 0;
  if (!count || !Array.isArray(scalars) || scalars.length === 0) return false;
  const values = scalars.slice(0, count).map(Number).filter(Number.isFinite);
  if (!values.length) return false;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(max - min, 1e-9);
  const colors = [];
  for (let i = 0; i < count; i++) {
    const raw = Number(scalars[i] ?? scalars[scalars.length - 1] ?? min);
    const color = scalarToColor((raw - min) / span, palette);
    colors.push(color.r, color.g, color.b);
  }
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  return true;
}

function createMaterial(theme, vertexColors = false) {
  const isDark = theme === "dark";
  return new THREE.MeshPhysicalMaterial({
    color: isDark ? 0xa2d1ff : 0xb8c7d9,
    roughness: isDark ? 0.3 : 0.42,
    metalness: 0.18,
    transmission: 0.02,
    clearcoat: 0.2,
    clearcoatRoughness: 0.35,
    sheen: 0.2,
    sheenColor: new THREE.Color(isDark ? 0x4d7db1 : 0xe7eff8),
    clippingPlanes: globalClippingPlanes,
    vertexColors
  });
}

function createEdgeMaterial(theme) {
  return new THREE.LineBasicMaterial({
    color: theme === "dark" ? 0x7aa7d3 : 0x5d6b83,
    transparent: true,
    opacity: theme === "dark" ? 0.44 : 0.28
  });
}

export function createShapeObject(payload, theme = "light") {
  const geometry = buildGeometry(payload.mesh);
  const scalars = payload.scalarField || payload.scalar_field || payload.mesh?.scalarField || payload.mesh?.scalars || [];
  const hasScalars = applyScalarColors(geometry, scalars, payload.palette || "viridis");
  const material = createMaterial(theme, hasScalars);
  const mesh = new THREE.Mesh(geometry, material);
  mesh.castShadow = true;
  mesh.receiveShadow = true;

  const wire = new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 32), createEdgeMaterial(theme));

  const group = new THREE.Group();
  group.add(mesh);
  group.add(wire);
  group.userData = {
    isKaijuObject: true,
    objectId: payload.objectId,
    label: payload.label,
    mesh,
    wire
  };

  return group;
}

export function updateShapeObject(group, payload, theme = "light") {
  const { mesh, wire } = group.userData;
  mesh.geometry.dispose();
  wire.geometry.dispose();
  wire.material.dispose();

  const geometry = buildGeometry(payload.mesh);
  const scalars = payload.scalarField || payload.scalar_field || payload.mesh?.scalarField || payload.mesh?.scalars || [];
  const hasScalars = applyScalarColors(geometry, scalars, payload.palette || "viridis");
  mesh.geometry = geometry;
  mesh.material.dispose();
  mesh.material = createMaterial(theme, hasScalars);
  wire.geometry = new THREE.EdgesGeometry(geometry, 32);
  wire.material = createEdgeMaterial(theme);
  group.userData.label = payload.label;
}

export function setWireframeOverlay(group, enabled = true) {
  if (group?.userData?.wire) {
    group.userData.wire.visible = !!enabled;
  }
}

export function setShapeSelection(group, isSelected, theme = "light") {
  const { mesh, wire } = group.userData;
  if (!mesh?.material || !wire?.material) {
    return;
  }

  mesh.material.emissive = new THREE.Color(isSelected ? (theme === "dark" ? 0x1f5580 : 0x92b7d5) : 0x000000);
  mesh.material.emissiveIntensity = isSelected ? 0.75 : 0;
  mesh.material.color = new THREE.Color(
    isSelected
      ? theme === "dark" ? 0xd0e6ff : 0xe5f1ff
      : theme === "dark" ? 0xa2d1ff : 0xb8c7d9
  );
  wire.material.color = new THREE.Color(
    isSelected
      ? theme === "dark" ? 0xffffff : 0x0f6cbd
      : theme === "dark" ? 0x7aa7d3 : 0x5d6b83
  );
  wire.material.opacity = isSelected ? 0.8 : theme === "dark" ? 0.44 : 0.28;
}

export function disposeShapeObject(group) {
  const { mesh, wire } = group.userData;
  mesh?.geometry?.dispose();
  mesh?.material?.dispose();
  wire?.geometry?.dispose();
  wire?.material?.dispose();
}
