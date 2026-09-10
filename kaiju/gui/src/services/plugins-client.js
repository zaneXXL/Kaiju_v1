const PLUGINS_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${PLUGINS_HTTP_BASE}${path}`, {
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
    throw new Error(payload?.error || `Plugin request failed with ${response.status}.`);
  }

  return payload;
}

export function fetchPluginsList() {
  return request("/api/plugins/list", { method: "GET" });
}

export function togglePlugin(payload) {
  return request("/api/plugins/toggle", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function installPlugin(payload) {
  return request("/api/plugins/install", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function updatePlugin(payload) {
  return request("/api/plugins/update", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function deletePlugin(name) {
  return request(`/api/plugins/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
}
