class SifaAudioSynthesizer {
  private ctx: AudioContext | null = null;
  private intervalId: number | null = null;
  private currentMode: "OFF" | "ACOUSTIC" | "BRAKE" = "OFF";
  private muted = false;

  public unlock(): void {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === "suspended") {
      void this.ctx.resume();
    }
  }

  public setMuted(m: boolean): void {
    this.muted = m;
    if (m) {
      this.stop();
    }
  }

  public updateState(acousticHorn: boolean, emergencyBrake: boolean): void {
    const next: "OFF" | "ACOUSTIC" | "BRAKE" = emergencyBrake
      ? "BRAKE"
      : acousticHorn
      ? "ACOUSTIC"
      : "OFF";

    if (this.muted || next === "OFF") {
      this.stop();
      return;
    }
    if (next === this.currentMode) {
      return;
    }
    this.stop();
    this.currentMode = next;
    this.triggerPulse(next);
    const periodMs = next === "BRAKE" ? 450 : 320;
    this.intervalId = window.setInterval(() => this.triggerPulse(next), periodMs);
  }

  private triggerPulse(mode: "ACOUSTIC" | "BRAKE"): void {
    if (!this.ctx || this.ctx.state !== "running") return;
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();

    osc.type = mode === "BRAKE" ? "sawtooth" : "square";
    osc.frequency.setValueAtTime(mode === "BRAKE" ? 640 : 940, now);
    if (mode === "ACOUSTIC") {
      osc.frequency.setValueAtTime(1120, now + 0.12);
    }

    gain.gain.setValueAtTime(0.001, now);
    gain.gain.exponentialRampToValueAtTime(0.11, now + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.22);

    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start(now);
    osc.stop(now + 0.24);
  }

  public stop(): void {
    if (this.intervalId !== null) {
      window.clearInterval(this.intervalId);
      this.intervalId = null;
    }
    this.currentMode = "OFF";
  }
}

export const sifaAudio = new SifaAudioSynthesizer();