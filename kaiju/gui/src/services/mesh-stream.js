const WS_BASE = import.meta.env.VITE_GEOMETRY_WS_URL ?? "ws://localhost:5052";

export class MeshStreamService extends EventTarget {
  async refresh(shapeId) {
    return new Promise((resolve, reject) => {
      // Connect requesting high-performance progressive binary format
      const socket = new WebSocket(`${WS_BASE}/ws/mesh/${encodeURIComponent(shapeId)}?binary=true`);
      socket.binaryType = "arraybuffer";
      let settled = false;

      socket.addEventListener("open", () => {
        this.dispatchEvent(new CustomEvent("status", { detail: { status: "connecting", shapeId } }));
      });

      socket.addEventListener("message", (event) => {
        try {
          let payload;
          if (event.data instanceof ArrayBuffer) {
            // Binary decoding
            const buffer = event.data;
            const view = new DataView(buffer);
            
            // Check Signature "KJMS"
            const sig = String.fromCharCode(view.getUint8(0), view.getUint8(1), view.getUint8(2), view.getUint8(3));
            if (sig !== "KJMS") {
              throw new Error("Invalid mesh stream signature.");
            }

            const lodCode = view.getInt32(4, true); // 0 = Coarse, 1 = Fine
            const vertexCount = view.getInt32(8, true);
            const faceCount = view.getInt32(12, true);

            // Read typed arrays directly (ensure alignment/offset safety)
            const vertices = new Float32Array(buffer, 16, vertexCount);
            const faces = new Int32Array(buffer, 16 + (vertexCount * 4), faceCount);

            payload = {
              shapeId,
              lod: lodCode === 0 ? "coarse" : "fine",
              vertices: Array.from(vertices),
              faces: Array.from(faces)
            };
          } else {
            // Text JSON fallback
            payload = JSON.parse(event.data);
          }

          // Emit event for this LOD chunk
          this.dispatchEvent(new CustomEvent("mesh", { detail: payload }));
          
          if (payload.lod === "fine" || !payload.lod) {
            settled = true;
            this.dispatchEvent(new CustomEvent("status", { detail: { status: "online", shapeId } }));
            resolve(payload);
          }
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
