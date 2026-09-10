# Kaiju GUI Panels

The workspace GUI is implemented in `kaiju/gui/src/app.js` with panel modules under `kaiju/gui/src/panels/`.

## Core Panels

- `toolbar.js`: Direct primitive, lattice, boolean, workspace, and Phase 5 sector shortcuts.
- `model-tree.js`: Shape registry, selection, focus, refresh, reorder, and checkpoint indicators.
- `properties.js`: Selected geometry, bounds, volume, and material properties.
- `simulation.js`: Audit timeline plus Modal, Coupled, Topology, and Transient launch cards.
- `export-panel.js`: STL, OpenVDB, and G-Code export surface.
- `ai-bar.js`: AI prompt, autopilot, multimodal, spatial edit, and search controls.
- `node-graph.js`: Sequential workflow graph with geometry, export, joint, and animation nodes.

## Phase 5 Visual Sectors

The `SECTORS` right tab hosts:

- `modal-panel.js`: Frequency spectrum, mode thumbnails, and frequency table.
- `coupled-panel.js`: Stress/temperature chart, CHT progress, heat bar, displacement toggle.
- `topology-panel.js`: SIMP iteration progress, density preview, volume fraction, convergence.
- `toolpath-panel.js`: Layer slider, infill selector, G-Code preview, time/cost/material estimates.
- `memory-panel.js`: Searchable AI memory browser with entry cards.
- `browser-panel.js`: Browser navigate/scrape/screenshot harness.
- `voice-panel.js`: Mic/TTS controls, waveform, transcript output.
- `web-search-panel.js`: Web search result cards and page reads.
- `checkpoint-panel.js`: Version timeline, save/list/restore controls.
- `todo-panel.js`: Task tracker with progress bar and priority badges.
- `assembly-panel.js`: Kinematic joint controls, torque chart, joint cards.
- `material-browser.js`: Material database search and comparison cards.
- `image-gen-panel.js`: Prompt/style controls and image preview.

## Viewport Enhancements

- `scene.js`: Scalar-field heatmaps, transient frame playback, and assembly joint gizmos.
- `mesh-loader.js`: Viridis, rainbow, and thermal scalar color mapping plus wireframe overlay control.
- `gizmo.js`: Measurement ruler and angular measurement arc helpers.
- `selection.js`: Object/face selection mode and Ctrl-click multi-select metadata.

## Settings Panels

Settings are routed through `pages/settings.js`. Phase 5 added:

- `panels/settings/voice.js`
- `panels/settings/memory.js`
- `panels/settings/manufacturing.js`
