export function sendBrowserNavigate(socket, { url = "" } = {}) {
  socket.send({ type: "browser_action", action: "navigate", url });
}

export function sendBrowserScrape(socket, { url = "" } = {}) {
  socket.send({ type: "browser_action", action: "scrape", url });
}

export function sendBrowserScreenshot(socket, { url = "" } = {}) {
  socket.send({ type: "browser_action", action: "screenshot", url });
}

export function sendWebSearch(socket, { query = "", limit = 6 } = {}) {
  socket.send({ type: "web_search", query, limit });
}

export function sendWebRead(socket, { url = "" } = {}) {
  socket.send({ type: "web_read", url });
}
