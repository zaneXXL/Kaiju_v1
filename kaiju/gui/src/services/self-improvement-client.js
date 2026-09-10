export function sendSelfImproveLearn(socket, payload = {}) {
  socket.send({ type: "self_improve_learn", ...payload });
}

export function sendSelfImprovePredict(socket, designParams = {}) {
  socket.send({ type: "self_improve_predict", design_params: designParams });
}

export function sendSelfImproveSuggest(socket, payload = {}) {
  socket.send({ type: "self_improve_suggest", ...payload });
}

export function sendSelfImproveConfidence(socket, prediction = null) {
  socket.send({ type: "self_improve_confidence", prediction });
}

export function sendSelfImproveRetrain(socket) {
  socket.send({ type: "self_improve_retrain", force: true });
}

export function sendPatternFind(socket, context = {}) {
  socket.send({ type: "pattern_find", context });
}

export function sendPatternList(socket, category = "") {
  socket.send({ type: "pattern_list", category });
}

