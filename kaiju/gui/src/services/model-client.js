const MODEL_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${MODEL_HTTP_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers ?? {}),
    },
    ...options,
  });

  let payload = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }

  if (!response.ok || payload?.ok === false) {
    throw new Error(payload?.error || `Model request failed with ${response.status}.`);
  }

  return payload;
}

export function fetchCurrentModel() {
  return request("/api/models/current", { method: "GET" });
}

export function fetchAvailableModels(provider = "", search = "") {
  const params = new URLSearchParams();
  if (provider) params.set("provider", provider);
  if (search) params.set("q", search);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  return request(`/api/models/available${suffix}`, { method: "GET" });
}

export function switchModel(payload) {
  return request("/api/models/switch", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function fetchAuxiliaryModels() {
  return request("/api/models/auxiliary", { method: "GET" });
}

export function patchAuxiliaryModels(payload) {
  return request("/api/models/auxiliary", {
    method: "PATCH",
    body: JSON.stringify(payload ?? {}),
  });
}
