export class Phase6AnimationPlayer {
  constructor({ onFrame } = {}) {
    this.frames = [];
    this.index = 0;
    this.playing = false;
    this.onFrame = onFrame;
    this._timer = null;
  }

  load(frames = []) {
    this.stop();
    this.frames = Array.isArray(frames) ? frames : [];
    this.index = 0;
    this.emit();
  }

  play(intervalMs = 80) {
    if (!this.frames.length) return;
    this.stop();
    this.playing = true;
    this._timer = window.setInterval(() => {
      this.index = (this.index + 1) % this.frames.length;
      this.emit();
    }, Math.max(16, intervalMs));
  }

  stop() {
    if (this._timer) {
      window.clearInterval(this._timer);
      this._timer = null;
    }
    this.playing = false;
  }

  seek(index) {
    if (!this.frames.length) return;
    this.index = Math.max(0, Math.min(Number(index) || 0, this.frames.length - 1));
    this.emit();
  }

  emit() {
    this.onFrame?.(this.frames[this.index] || null, this.index);
  }
}

export function createShapeMemoryTimeline(frames = []) {
  return {
    frameCount: Array.isArray(frames) ? frames.length : 0,
    frames: Array.isArray(frames) ? frames : [],
    summary: `${Array.isArray(frames) ? frames.length : 0} shape-memory animation frames ready.`
  };
}
