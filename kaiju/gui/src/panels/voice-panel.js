import { escapeHtml, getReport, panelHeader, readField, resultSummary } from "./panel-kit.js";

export function createVoicePanel(container, callbacks = {}) {
  container.innerHTML = `
    ${panelHeader("Voice Mode", "Audio Control Sector")}
    <div class="panel-voice-controls">
      <button type="button" class="panel-mic-button" data-role="transcribe">MIC</button>
      <div class="panel-waveform" aria-hidden="true">${Array.from({ length: 16 }, (_, i) => `<span style="--i:${i}"></span>`).join("")}</div>
    </div>
    <textarea name="text" class="panel-textarea" placeholder="Speak or type a prompt to synthesize...">Create a lightweight ribbed bracket in aluminum.</textarea>
    <div class="panel-control-row">
      <select name="voice"><option>alloy</option><option>verse</option><option>nova</option></select>
      <button type="button" class="ghost-button" data-role="synthesize">TTS Playback</button>
    </div>
    <div data-role="body"></div>
  `;

  container.querySelector("[data-role='transcribe']").addEventListener("click", () => callbacks.onVoiceTranscribe?.({ text: readField(container, "text") }));
  container.querySelector("[data-role='synthesize']").addEventListener("click", () => callbacks.onVoiceSynthesize?.({ text: readField(container, "text"), voice: readField(container, "voice", "alloy") }));

  const body = container.querySelector("[data-role='body']");
  return {
    update(state) {
      const report = getReport(state, "voiceResult");
      body.innerHTML = `
        <article class="analysis-card">
          <h4>Transcript</h4>
          <p>${escapeHtml(report.transcript || report.text || report.audio_path || resultSummary(report, "Voice responses will be shown here."))}</p>
        </article>
      `;
    }
  };
}
