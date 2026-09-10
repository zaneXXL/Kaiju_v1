import { renderSectionGroups } from "./shared.js";

export const displayPanel = {
  id: "display",
  title: "Display",
  summary: "Theme, personality, dashboard surface, privacy, voice, and transcription.",
  sectionKeys: ["display", "dashboard", "privacy", "tts", "stt", "voice"],
  render({ schema, config }) {
    return `
      <section class="settings-panel-copy">
        <p class="panel-eyebrow">Interface</p>
        <h2>Display and Interaction Style</h2>
        <p>Control the tone, density, theme, voice, and dashboard behavior seen across CLI, gateway, and Kaiju’s new web surfaces.</p>
      </section>
      ${renderSectionGroups(schema, config, [
        {
          eyebrow: "Display",
          title: "UI Presentation",
          description: "Compactness, live formatting, runtime footer controls, and dashboard theme.",
          keys: ["display", "dashboard", "privacy"],
        },
        {
          eyebrow: "Voice",
          title: "Speech and Audio",
          description: "Voice capture, text-to-speech, and transcription defaults for multimodal interaction.",
          keys: ["tts", "stt", "voice"],
        },
      ])}
    `;
  },
};
