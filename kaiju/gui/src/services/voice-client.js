export function sendVoiceTranscribe(socket, { text = "", audioPath = "" } = {}) {
  socket.send({ type: "voice_transcribe", text, transcript: text, audio_path: audioPath });
}

export function sendVoiceSynthesize(socket, { text = "", voice = "alloy" } = {}) {
  socket.send({ type: "voice_synthesize", text, voice });
}
