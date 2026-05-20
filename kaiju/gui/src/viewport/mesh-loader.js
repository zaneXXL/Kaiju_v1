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

function createMaterial(theme) {
  const isDark = theme === "dark";
  return new THREE.MeshPhysicalMaterial({
    color: isDark ? 0xa2d1ff : 0xb8c7d9,
    roughness: isDark ? 0.3 : 0.42,
    metalness: 0.18,
    transmission: 0.02,
    clearcoat: 0.2,
    clearcoatRoughness: 0.35,
    sheen: 0.2,
    sheenColor: new THREE.Color(isDark ? 0x4d7db1 : 0xe7eff8)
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
  const material = createMaterial(theme);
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
  mesh.geometry = geometry;
  mesh.material.dispose();
  mesh.material = createMaterial(theme);
  wire.geometry = new THREE.EdgesGeometry(geometry, 32);
  wire.material = createEdgeMaterial(theme);
  group.userData.label = payload.label;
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
