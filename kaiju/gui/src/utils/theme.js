const THEME_KEY = "kaiju.gui.theme";

export function getStoredTheme() {
  const stored = window.localStorage.getItem(THEME_KEY);
  if (stored === "light" || stored === "dark") {
    return stored;
  }

  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(theme) {
  const resolved = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = resolved;
  window.localStorage.setItem(THEME_KEY, resolved);
  window.dispatchEvent(new CustomEvent("kaiju:theme", { detail: { theme: resolved } }));
  return resolved;
}

export function bootstrapTheme() {
  return applyTheme(getStoredTheme());
}

export function toggleTheme(currentTheme) {
  return applyTheme(currentTheme === "dark" ? "light" : "dark");
}
