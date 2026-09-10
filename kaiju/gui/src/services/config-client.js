const CONFIG_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${CONFIG_HTTP_BASE}${path}`, {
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
    throw new Error(payload?.error || `Config request failed with ${response.status}.`);
  }

  return payload;
}

export function fetchConfig() {
  return request("/api/config", { method: "GET" });
}

export function fetchConfigRaw() {
  return request("/api/config/raw", { method: "GET" });
}

export function fetchConfigSchema() {
  return request("/api/config/schema", { method: "GET" });
}

export function patchConfig(payload) {
  return request("/api/config", {
    method: "PATCH",
    body: JSON.stringify(payload ?? {}),
  });
}

export function resetConfig() {
  return request("/api/config/reset", {
    method: "POST",
    body: JSON.stringify({}),
  });
}
