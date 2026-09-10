export function sendCheckpointSave(socket, { label = "GUI checkpoint", files = [] } = {}) {
  socket.send({ type: "checkpoint_save", label, files });
}

export function sendCheckpointList(socket) {
  socket.send({ type: "checkpoint_list" });
}

export function sendCheckpointRestore(socket, { checkpointId = "" } = {}) {
  socket.send({ type: "checkpoint_restore", checkpoint_id: checkpointId });
}
