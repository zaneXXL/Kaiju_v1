export function sendContextGraphQuery(socket, { query = "" } = {}) {
  socket.send({ type: "context_graph_query", query });
}

export function sendContextGraphVisualize(socket, { rootId = "", depth = 2 } = {}) {
  socket.send({ type: "context_graph_visualize", root_id: rootId, depth });
}

export function sendContextGraphSuggest(socket, { constraints = {} } = {}) {
  socket.send({ type: "context_graph_suggest", constraints });
}

export function sendContextGraphAddNode(socket, { nodeType = "user_intent", label = "", tags = "" } = {}) {
  const tagList = Array.isArray(tags)
    ? tags
    : String(tags || "").split(",").map((tag) => tag.trim()).filter(Boolean);
  socket.send({
    type: "context_graph_add_node",
    node: {
      id: `${nodeType}:${label || Date.now()}`,
      node_type: nodeType,
      data: { label },
      tags: tagList,
      confidence: 1
    }
  });
}

export function sendContextGraphAutoLearn(socket, enabled = true) {
  socket.send({ type: "context_graph_auto_learn", enabled });
}
