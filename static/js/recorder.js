/* MeetMind AI - recorder.js
   Thin wrapper around the browser MediaRecorder API. Microphone recording
   depends on browser support and a secure context (HTTPS or localhost) and
   explicit user permission - this module fails gracefully and never
   assumes recording is available. Manual audio upload always works
   regardless of what happens here. */

class MeetingRecorder {
  constructor() {
    this.mediaRecorder = null;
    this.stream = null;
    this.chunks = [];
    this.state = "idle"; // idle | recording | paused | stopped
    this.startedAt = null;
    this.pausedAccum = 0;
    this.pauseStartedAt = null;
    this.onTick = null;
    this.onStateChange = null;
    this._timerHandle = null;
    this.audioContext = null;
    this.analyser = null;
  }

  static isSupported() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  }

  async start() {
    if (!MeetingRecorder.isSupported()) {
      throw new Error(
        "Microphone recording isn't available in this browser or context (it requires HTTPS or localhost, " +
        "and a browser that supports the MediaRecorder API). You can still upload a meeting recording manually."
      );
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      if (err && err.name === "NotAllowedError") {
        throw new Error("Microphone access was denied. Allow microphone access in your browser to record, or upload a recording instead.");
      }
      throw new Error("Could not access the microphone: " + (err && err.message ? err.message : "unknown error"));
    }

    const mimeType = MeetingRecorder._pickMimeType();
    this.chunks = [];
    this.mediaRecorder = new MediaRecorder(this.stream, mimeType ? { mimeType } : undefined);
    this.mediaRecorder.ondataavailable = (e) => { if (e.data && e.data.size > 0) this.chunks.push(e.data); };

    this._setupAnalyser();

    this.mediaRecorder.start(1000);
    this.state = "recording";
    this.startedAt = Date.now();
    this.pausedAccum = 0;
    this._startTimer();
    this._emitState();
  }

  pause() {
    if (this.state !== "recording") return;
    this.mediaRecorder.pause();
    this.state = "paused";
    this.pauseStartedAt = Date.now();
    this._emitState();
  }

  resume() {
    if (this.state !== "paused") return;
    this.mediaRecorder.resume();
    this.pausedAccum += Date.now() - this.pauseStartedAt;
    this.pauseStartedAt = null;
    this.state = "recording";
    this._emitState();
  }

  stop() {
    return new Promise((resolve) => {
      if (!this.mediaRecorder || this.state === "idle" || this.state === "stopped") {
        resolve(null);
        return;
      }
      this.mediaRecorder.onstop = () => {
        this._stopTimer();
        this.state = "stopped";
        const blob = new Blob(this.chunks, { type: this.mediaRecorder.mimeType || "audio/webm" });
        this._teardownStream();
        this._emitState();
        resolve(blob);
      };
      this.mediaRecorder.stop();
    });
  }

  elapsedSeconds() {
    if (!this.startedAt) return 0;
    const pauseAdj = this.state === "paused" && this.pauseStartedAt ? Date.now() - this.pauseStartedAt : 0;
    return Math.max(0, (Date.now() - this.startedAt - this.pausedAccum - pauseAdj) / 1000);
  }

  getAnalyserLevel() {
    if (!this.analyser) return 0;
    const data = new Uint8Array(this.analyser.frequencyBinCount);
    this.analyser.getByteFrequencyData(data);
    const avg = data.reduce((a, b) => a + b, 0) / data.length;
    return avg / 255;
  }

  reset() {
    this._stopTimer();
    this._teardownStream();
    this.mediaRecorder = null;
    this.chunks = [];
    this.state = "idle";
    this.startedAt = null;
    this.pausedAccum = 0;
  }

  _setupAnalyser() {
    try {
      this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
      const source = this.audioContext.createMediaStreamSource(this.stream);
      this.analyser = this.audioContext.createAnalyser();
      this.analyser.fftSize = 64;
      source.connect(this.analyser);
    } catch (e) {
      this.analyser = null; // waveform visual is optional - recording still works without it
    }
  }

  _teardownStream() {
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.audioContext) {
      this.audioContext.close().catch(() => {});
      this.audioContext = null;
      this.analyser = null;
    }
  }

  _startTimer() {
    this._stopTimer();
    this._timerHandle = setInterval(() => { if (this.onTick) this.onTick(this.elapsedSeconds()); }, 250);
  }

  _stopTimer() {
    if (this._timerHandle) { clearInterval(this._timerHandle); this._timerHandle = null; }
  }

  _emitState() {
    if (this.onStateChange) this.onStateChange(this.state);
  }

  static _pickMimeType() {
    const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
    for (const c of candidates) {
      if (window.MediaRecorder && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(c)) return c;
    }
    return "";
  }
}
