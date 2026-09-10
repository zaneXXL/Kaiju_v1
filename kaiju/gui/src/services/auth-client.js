const AUTH_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${AUTH_HTTP_BASE}${path}`, {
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
    throw new Error(payload?.error || `Auth request failed with ${response.status}.`);
  }

  return payload;
}

export function fetchAuthStatus() {
  return request("/api/auth/status", { method: "GET" });
}

export function fetchAuthProviders() {
  return request("/api/auth/providers", { method: "GET" });
}

export function fetchAuthEnv() {
  return request("/api/auth/env", { method: "GET" });
}

export function startLogin(payload) {
  return request("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function saveApiKey(payload) {
  return request("/api/auth/api-key", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function logoutProvider(providerId = "") {
  return request("/api/auth/logout", {
    method: "POST",
    body: JSON.stringify({ provider_id: providerId }),
  });
}

export function fetchAuthSession(sessionId) {
  return request(`/api/auth/sessions/${encodeURIComponent(sessionId)}`, { method: "GET" });
}

export function cancelAuthSession(sessionId) {
  return request(`/api/auth/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
}
