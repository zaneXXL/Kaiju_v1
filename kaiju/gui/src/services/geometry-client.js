const HTTP_BASE = import.meta.env.VITE_GEOMETRY_HTTP_URL ?? "http://localhost:5052";

export function buildMeshUrl(shapeId) {
  return `${HTTP_BASE}/api/mesh/${encodeURIComponent(shapeId)}`;
}

export function buildHealthUrl() {
  return `${HTTP_BASE}/`;
}

export async function pingGeometryServer() {
  const response = await fetch(buildHealthUrl(), {
    method: "GET"
  });

  if (!response.ok) {
    throw new Error(`Geometry server returned ${response.status}.`);
  }

  return response.text();
}

export async function fetchMeshPreview(shapeId) {
  const response = await fetch(buildMeshUrl(shapeId), {
    headers: {
      "Accept": "application/json"
    }
  });

  if (!response.ok) {
    throw new Error(`Mesh fetch failed with ${response.status}.`);
  }

  const payload = await response.json();
  return normalizeMeshPayload(payload);
}

export function normalizeMeshPayload(payload) {
  return {
    shapeId: payload.shapeId,
    label: payload.label ?? payload.shapeId,
    mesh: {
      vertices: Array.isArray(payload.vertices) ? payload.vertices : payload.mesh?.vertices ?? [],
      faces: Array.isArray(payload.faces) ? payload.faces : payload.mesh?.faces ?? []
    },
    volumeCubicMm: payload.volumeCubicMm ?? payload.volume_cubic_mm ?? 0
  };
}

export function defaultExportPath(shapeLabel, format) {
  const safeStem = (shapeLabel || "kaiju_shape")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "") || "kaiju_shape";
  const extension = format === "openvdb" ? "vdb" : format;
  return `outputs/exports/${safeStem}.${extension}`;
}
