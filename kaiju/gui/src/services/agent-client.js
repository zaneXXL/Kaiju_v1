const AGENT_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${AGENT_HTTP_BASE}${path}`, {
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
    throw new Error(payload?.error || `Agent request failed with ${response.status}.`);
  }

  return payload;
}

function buildQuery(params = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    query.set(key, String(value));
  }
  const text = query.toString();
  return text ? `?${text}` : "";
}

export function fetchAgentStatus() {
  return request("/api/agent/status", { method: "GET" });
}

export function fetchAgentDoctor(fix = false) {
  return request(`/api/agent/doctor${buildQuery({ fix: fix ? 1 : 0 })}`, { method: "GET" });
}

export function fetchAgentLogs(params = {}) {
  return request(`/api/agent/logs${buildQuery(params)}`, { method: "GET" });
}

export function fetchAgentSessions(params = {}) {
  const limit = typeof params === "number" ? params : (params.limit ?? 25);
  const offset = typeof params === "number" ? 0 : (params.offset ?? 0);
  const source = typeof params === "number" ? "" : (params.source ?? "");
  return request(`/api/agent/sessions${buildQuery({ limit, offset, source })}`, { method: "GET" });
}

export function fetchAgentUsage(days = 30) {
  return request(`/api/agent/usage${buildQuery({ days })}`, { method: "GET" });
}

export function fetchAgentCron(payload = {}) {
  return request("/api/agent/cron", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function listAgentCronJobs(showAll = false) {
  return fetchAgentCron({ action: "list", show_all: showAll });
}

export function createAgentCronJob(payload = {}) {
  return fetchAgentCron({ action: "create", ...payload });
}

export function updateAgentCronJob(payload = {}) {
  return fetchAgentCron({ action: "update", ...payload });
}

export function triggerAgentCronJob(jobId) {
  return fetchAgentCron({ action: "trigger", job_id: jobId });
}

export function toggleAgentCronJob(jobId, enabled) {
  return fetchAgentCron({
    action: enabled ? "resume" : "pause",
    job_id: jobId,
  });
}

export function deleteAgentCronJob(jobId) {
  return fetchAgentCron({ action: "delete", job_id: jobId });
}
