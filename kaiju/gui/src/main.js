import "../index.css";
import { createSplashScreen } from "./pages/splash.js";
import { renderAuthPage } from "./pages/auth.js";
import { renderDashboardPage } from "./pages/dashboard.js";
import { renderGatewayPage } from "./pages/gateway.js";
import { renderSettingsPage } from "./pages/settings.js";
import { fetchAuthStatus } from "./services/auth-client.js";
import { bootstrapTheme } from "./utils/theme.js";
import { currentRoute, onRouteChange, setRoute } from "./utils/router.js";

const appRoot = document.getElementById("app");
const splash = createSplashScreen(document.body);
let workspaceBooted = false;
let currentView = null;
let renderToken = 0;

bootstrapTheme();

function destroyCurrentView() {
  currentView?.destroy?.();
  currentView = null;
}

function openWorkspace() {
  setRoute("workspace");
  window.location.reload();
}

function openAuth() {
  setRoute("auth");
}

function openGateway() {
  setRoute("gateway");
}

function openDashboard() {
  setRoute("dashboard");
}

async function renderRoute() {
  const token = ++renderToken;
  const route = currentRoute();
  let status = null;
  splash.update(0, "Checking auth");
  try {
    status = await fetchAuthStatus();
  } catch {
    status = { authenticated: false };
  }
  if (token !== renderToken) return;

  if (!route) {
    setRoute(status?.authenticated ? "workspace" : "auth", { replace: true });
    return;
  }

  document.body.dataset.route = route;
  document.title = route === "workspace"
    ? "KAIJU LCEM Workspace"
    : route === "dashboard"
      ? "KAIJU Agent Dashboard"
    : route === "gateway"
      ? "KAIJU Gateway"
    : route === "settings"
      ? "KAIJU Settings"
      : "KAIJU Authentication";

  if (route === "workspace") {
    if (!status?.authenticated) {
      setRoute("auth", { replace: true });
      return;
    }
    destroyCurrentView();
    if (!workspaceBooted) {
      workspaceBooted = true;
      splash.update(1, "Loading workspace");
      await import("./app.js");
    }
    splash.complete();
    return;
  }

  if (workspaceBooted) {
    window.location.reload();
    return;
  }

  destroyCurrentView();
  splash.update(2, "Rendering interface");
  if (route === "gateway") {
    currentView = renderGatewayPage(appRoot, {
      authStatus: status,
      onAuth: () => setRoute("auth"),
      onDashboard: () => openDashboard(),
      onWorkspace: () => {
        if (status?.authenticated) openWorkspace();
        else setRoute("auth");
      },
    });
    splash.complete();
    return;
  }

  if (route === "settings") {
    currentView = renderSettingsPage(appRoot, {
      authStatus: status,
      onAuth: () => setRoute("auth"),
      onGateway: () => openGateway(),
      onDashboard: () => openDashboard(),
      onWorkspace: () => {
        if (status?.authenticated) openWorkspace();
        else setRoute("auth");
      },
    });
    splash.complete();
    return;
  }

  if (route === "dashboard") {
    currentView = renderDashboardPage(appRoot, {
      authStatus: status,
      onAuth: () => setRoute("auth"),
      onGateway: () => openGateway(),
      onSettings: () => setRoute("settings"),
      onWorkspace: () => {
        if (status?.authenticated) openWorkspace();
        else setRoute("auth");
      },
    });
    splash.complete();
    return;
  }

  currentView = renderAuthPage(appRoot, {
    onAuthenticated: () => openWorkspace(),
    onSettings: () => setRoute("settings"),
    onGateway: () => setRoute("gateway"),
    onDashboard: () => openDashboard(),
    onLogout: () => setRoute("auth", { replace: true }),
  });
  splash.complete();
}

onRouteChange(() => {
  renderRoute();
});

renderRoute();
