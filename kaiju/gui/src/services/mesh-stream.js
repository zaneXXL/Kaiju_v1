const WS_BASE = import.meta.env.VITE_GEOMETRY_WS_URL ?? "ws://localhost:5052";

export class MeshStreamService extends EventTarget {
  async refresh(shapeId) {
    return new Promise((resolve, reject) => {
      const socket = new WebSocket(`${WS_BASE}/ws/mesh/${encodeURIComponent(shapeId)}`);
      let settled = false;

      socket.addEventListener("open", () => {
        this.dispatchEvent(new CustomEvent("status", { detail: { status: "connecting", shapeId } }));
      });

      socket.addEventListener("message", (event) => {
        try {
          const payload = JSON.parse(event.data);
          settled = true;
          this.dispatchEvent(new CustomEvent("mesh", { detail: payload }));
          this.dispatchEvent(new CustomEvent("status", { detail: { status: "online", shapeId } }));
          resolve(payload);
        } catch (error) {
          reject(error);
        }
      });

      socket.addEventListener("error", () => {
        if (!settled) {
          settled = true;
          this.dispatchEvent(new CustomEvent("status", { detail: { status: "error", shapeId } }));
          reject(new Error("Mesh stream connection failed."));
        }
      });

      socket.addEventListener("close", () => {
        if (!settled) {
          settled = true;
          this.dispatchEvent(new CustomEvent("status", { detail: { status: "offline", shapeId } }));
          reject(new Error("Mesh stream closed before data arrived."));
        }
      });
    });
  }
}
