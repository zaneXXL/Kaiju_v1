export class WsClient extends EventTarget {
  constructor(url, options = {}) {
    super();
    this.url = url;
    this.name = options.name ?? "socket";
    this.reconnectDelayMs = options.reconnectDelayMs ?? 1200;
    this.maxReconnectDelayMs = options.maxReconnectDelayMs ?? 6000;
    this.socket = null;
    this.pendingMessages = [];
    this.status = "offline";
    this.manualClose = false;
    this.reconnectTimer = 0;
  }

  connect() {
    if (this.socket && (this.socket.readyState === WebSocket.OPEN || this.socket.readyState === WebSocket.CONNECTING)) {
      return;
    }

    this.manualClose = false;
    this._setStatus("connecting");

    try {
      this.socket = new WebSocket(this.url);
    } catch (error) {
      this._setStatus("error", { error: String(error) });
      this._scheduleReconnect();
      return;
    }

    this.socket.addEventListener("open", () => {
      this._setStatus("online");
      this._flushQueue();
    });

    this.socket.addEventListener("message", (event) => {
      let detail = event.data;
      try {
        detail = JSON.parse(event.data);
      } catch {
        detail = { type: "raw", payload: event.data };
      }

      this.dispatchEvent(new CustomEvent("message", { detail }));
    });

    this.socket.addEventListener("error", () => {
      this._setStatus("error");
    });

    this.socket.addEventListener("close", (event) => {
      this.socket = null;
      if (this.manualClose) {
        this._setStatus("offline", { code: event.code });
        return;
      }

      this._setStatus("connecting", { code: event.code });
      this._scheduleReconnect();
    });
  }

  close() {
    this.manualClose = true;
    window.clearTimeout(this.reconnectTimer);
    if (this.socket) {
      this.socket.close();
    }
  }

  reconnect() {
    this.manualClose = false;
    window.clearTimeout(this.reconnectTimer);
    if (this.socket) {
      try {
        this.socket.close();
      } catch {
        this.socket = null;
        this._scheduleReconnect();
      }
      return;
    }
    this._scheduleReconnect();
  }

  isOpen() {
    return this.socket?.readyState === WebSocket.OPEN;
  }

  send(payload) {
    const serialized = typeof payload === "string" ? payload : JSON.stringify(payload);
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(serialized);
      return;
    }

    this.pendingMessages.push(serialized);
    this.connect();
  }

  waitFor(match, options = {}) {
    const timeoutMs = options.timeoutMs ?? 15000;
    return new Promise((resolve, reject) => {
      let timeoutId = 0;

      const cleanup = () => {
        window.clearTimeout(timeoutId);
        this.removeEventListener("message", onMessage);
      };

      const onMessage = (event) => {
        try {
          if (match(event.detail)) {
            cleanup();
            resolve(event.detail);
          }
        } catch (error) {
          cleanup();
          reject(error);
        }
      };

      timeoutId = window.setTimeout(() => {
        cleanup();
        reject(new Error(`Timed out waiting for ${this.name} message.`));
      }, timeoutMs);

      this.addEventListener("message", onMessage);
    });
  }

  _flushQueue() {
    while (this.pendingMessages.length > 0 && this.socket?.readyState === WebSocket.OPEN) {
      const payload = this.pendingMessages.shift();
      if (payload) {
        this.socket.send(payload);
      }
    }
  }

  _scheduleReconnect() {
    if (this.manualClose) {
      return;
    }

    window.clearTimeout(this.reconnectTimer);
    const delay = Math.min(this.maxReconnectDelayMs, this.reconnectDelayMs);
    this.reconnectTimer = window.setTimeout(() => this.connect(), delay);
    this.reconnectDelayMs = Math.min(this.maxReconnectDelayMs, this.reconnectDelayMs * 1.35);
  }

  _setStatus(status, extra = {}) {
    this.status = status;
    if (status === "online") {
      this.reconnectDelayMs = 1200;
    }

    this.dispatchEvent(
      new CustomEvent("status", {
        detail: {
          name: this.name,
          status,
          ...extra
        }
      })
    );
  }
}
