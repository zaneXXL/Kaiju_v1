const GATEWAY_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${GATEWAY_HTTP_BASE}${path}`, {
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
    throw new Error(payload?.error || `Gateway request failed with ${response.status}.`);
  }

  return payload;
}

export function fetchGatewayStatus() {
  return request("/api/gateway/status", { method: "GET" });
}

export function startGateway() {
  return request("/api/gateway/start", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function stopGateway() {
  return request("/api/gateway/stop", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function fetchGatewayPlatforms() {
  return request("/api/gateway/platforms", { method: "GET" });
}

export function patchGatewayPlatform(payload) {
  return request("/api/gateway/platforms", {
    method: "PATCH",
    body: JSON.stringify(payload ?? {}),
  });
}

export function fetchGatewaySessions(limit = 25) {
  return request(`/api/gateway/sessions?limit=${encodeURIComponent(String(limit))}`, { method: "GET" });
}
