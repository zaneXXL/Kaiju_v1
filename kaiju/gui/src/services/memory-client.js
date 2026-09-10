export function sendMemoryStore(socket, { content = "", tags = "" } = {}) {
  const tagList = Array.isArray(tags) ? tags : String(tags || "").split(",").map((tag) => tag.trim()).filter(Boolean);
  socket.send({ type: "memory_store", content, tags: tagList });
}

export function sendMemoryRecall(socket, { query = "", limit = 12 } = {}) {
  socket.send({ type: "memory_recall", query, limit });
}

export function sendMemoryList(socket, { limit = 24 } = {}) {
  socket.send({ type: "memory_list", limit });
}
