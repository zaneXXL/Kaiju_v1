export class KaijuIotClient {
  constructor(url = "ws://localhost:8765/digital-twin") {
    this.url = url;
    this.socket = null;
    this.listeners = new Set();
  }

  connect() {
    if (this.socket && this.socket.readyState <= 1) return this.socket;
    this.socket = new WebSocket(this.url);
    this.socket.addEventListener("message", (event) => {
      let payload = event.data;
      try {
        payload = JSON.parse(event.data);
      } catch {
        payload = { type: "raw", data: event.data };
      }
      this.listeners.forEach((listener) => listener(payload));
    });
    return this.socket;
  }

  onSample(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  sendSample(sample) {
    const payload = JSON.stringify({ type: "digital_twin_sample", sample });
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(payload);
    }
  }
}
