const SIM_HTTP_BASE = import.meta.env.VITE_AUTH_HTTP_URL ?? "http://127.0.0.1:5053";

export async function fetchSimulationField(fieldPath, limit = 18000) {
  if (!fieldPath) return null;
  const query = new URLSearchParams({
    path: fieldPath,
    limit: String(limit)
  });
  const response = await fetch(`${SIM_HTTP_BASE}/api/simulation/field?${query.toString()}`, {
    headers: { Accept: "application/json" }
  });
  let payload = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }
  if (!response.ok || payload?.ok === false) {
    throw new Error(payload?.error || `Simulation field fetch failed with ${response.status}.`);
  }
  return payload.field || payload;
}
