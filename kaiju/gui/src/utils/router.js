const VALID_ROUTES = new Set(["auth", "workspace", "settings", "gateway", "dashboard"]);

export function normalizeRoute(route) {
  const cleaned = String(route || "")
    .trim()
    .replace(/^#\/?/, "")
    .replace(/^\/+/, "")
    .toLowerCase();
  return VALID_ROUTES.has(cleaned) ? cleaned : "";
}

export function currentRoute() {
  return normalizeRoute(window.location.hash);
}

export function setRoute(route, options = {}) {
  const normalized = normalizeRoute(route) || "auth";
  const hash = `#/${normalized}`;
  if (options.replace) {
    const next = `${window.location.pathname}${window.location.search}${hash}`;
    window.history.replaceState(null, "", next);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    return normalized;
  }
  window.location.hash = hash;
  return normalized;
}

export function onRouteChange(listener) {
  const handler = () => listener(currentRoute());
  window.addEventListener("hashchange", handler);
  return () => window.removeEventListener("hashchange", handler);
}
