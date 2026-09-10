export class KaijuXrController {
  constructor({ scene, renderer, onStatus } = {}) {
    this.scene = scene;
    this.renderer = renderer;
    this.onStatus = onStatus;
    this.session = null;
  }

  async isSupported() {
    return Boolean(navigator.xr && await navigator.xr.isSessionSupported?.("immersive-ar"));
  }

  async enter(mode = "immersive-ar") {
    if (!navigator.xr) {
      this.onStatus?.({ status: "unsupported", message: "WebXR is not available in this browser." });
      return null;
    }
    this.session = await navigator.xr.requestSession(mode, { optionalFeatures: ["local-floor", "bounded-floor", "hand-tracking"] });
    this.renderer?.xr?.setSession?.(this.session);
    this.onStatus?.({ status: "running", mode, controls: ["pinch", "grab", "scale", "measure"] });
    return this.session;
  }

  async exit() {
    if (this.session?.end) {
      await this.session.end();
    }
    this.session = null;
    this.onStatus?.({ status: "stopped" });
  }
}
