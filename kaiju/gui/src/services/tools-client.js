const TOOLS_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${TOOLS_HTTP_BASE}${path}`, {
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
    throw new Error(payload?.error || `Tools request failed with ${response.status}.`);
  }

  return payload;
}

export function fetchToolStatus() {
  return request("/api/tools/status", { method: "GET" });
}

export function fetchToolCategories() {
  return request("/api/tools/categories", { method: "GET" });
}

export function patchToolConfig(payload) {
  return request("/api/tools/config", {
    method: "PATCH",
    body: JSON.stringify(payload ?? {}),
  });
}

export function saveToolEnv(payload) {
  return request("/api/tools/env", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}
