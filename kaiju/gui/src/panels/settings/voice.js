import { renderSectionGroups } from "./shared.js";

export const voicePanel = {
  id: "voice",
  title: "Voice",
  summary: "Speech input, TTS voice selection, and transcript automation.",
  sectionKeys: ["voice", "tts", "transcription", "audio"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Voice Mode</p>
        <h2>Voice Interaction Settings</h2>
        <p>Configure mic capture, transcript routing, TTS voice defaults, and optional auto-transcribe behavior for the Phase 5 voice panel.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Speech",
          title: "Transcription and Playback",
          description: "When these sections exist in the runtime schema, the controls below write directly to the shared config file.",
          keys: ["voice", "tts", "transcription", "audio"],
        },
      ])}
      <section class="settings-group">
        <header class="settings-group-head">
          <div>
            <p class="panel-eyebrow">Defaults</p>
            <h2>GUI Fallback Defaults</h2>
          </div>
          <p>Shown when the active config schema has not exposed dedicated voice keys yet.</p>
        </header>
        <div class="panel-settings-fallback">
          <label><span>TTS voice</span><input value="alloy" readonly /></label>
          <label><span>Whisper model</span><input value="whisper-1" readonly /></label>
          <label><span>Auto-transcribe</span><input type="checkbox" checked disabled /></label>
        </div>
      </section>
    `;
  },
};
