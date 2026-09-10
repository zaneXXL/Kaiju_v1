export class KaijuCollaborationClient {
  constructor(url = "ws://localhost:8765/collaboration") {
    this.url = url;
    this.socket = null;
    this.handlers = new Set();
  }

  connect(user = { id: "operator", name: "Operator" }) {
    if (this.socket && this.socket.readyState <= 1) return this.socket;
    this.socket = new WebSocket(this.url);
    this.socket.addEventListener("open", () => this.send("join", user));
    this.socket.addEventListener("message", (event) => {
      let payload = event.data;
      try {
        payload = JSON.parse(event.data);
      } catch {
        payload = { type: "raw", data: event.data };
      }
      this.handlers.forEach((handler) => handler(payload));
    });
    return this.socket;
  }

  onEvent(handler) {
    this.handlers.add(handler);
    return () => this.handlers.delete(handler);
  }

  send(type, payload = {}) {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ type, payload }));
    }
  }
}
