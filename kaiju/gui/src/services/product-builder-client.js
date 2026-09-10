export function sendProductPlan(socket, prompt = "") {
  socket.send({ type: "product_plan", prompt });
}

export function sendProductBuild(socket, payload = {}) {
  socket.send({ type: "product_build", ...payload });
}

export function sendProductValidate(socket, assembly = null) {
  socket.send({ type: "product_validate", assembly });
}

export function sendProductIterate(socket, assembly = null, feedback = "") {
  socket.send({ type: "product_iterate", assembly, feedback });
}

