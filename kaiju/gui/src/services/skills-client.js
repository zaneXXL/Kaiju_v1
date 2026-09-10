const SKILLS_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

async function request(path, options = {}) {
  const response = await fetch(`${SKILLS_HTTP_BASE}${path}`, {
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
    throw new Error(payload?.error || `Skills request failed with ${response.status}.`);
  }

  return payload;
}

export function fetchInstalledSkills() {
  return request("/api/skills/installed", { method: "GET" });
}

export function fetchSkillsHub(query = "", source = "all", page = 1, pageSize = 24) {
  const params = new URLSearchParams();
  if (query) params.set("q", query);
  if (source) params.set("source", source);
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  return request(`/api/skills/hub?${params.toString()}`, { method: "GET" });
}

export function installSkill(payload) {
  return request("/api/skills/install", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function uninstallSkill(name) {
  return request(`/api/skills/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
}

export function toggleSkill(payload) {
  return request("/api/skills/toggle", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}
