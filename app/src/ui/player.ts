// Plays a part with the browser's own synthesiser (Web Audio): no sound files
// to download, and one clock for the sound and the playhead.
//
// Notes are handed to the audio clock a little ahead of time, each to start at
// an exact moment on it.  The playhead reads the same clock, less the time the
// sound takes to leave the device, so what is seen is what is being heard.

import type { PlayNote, Playback } from '../core/playback';

/** How far ahead notes are handed over, in seconds: more when timers are slowed down. */
const AHEAD = 0.3;
const AHEAD_HIDDEN = 3;
const TICK = 25;

let shared: { context: AudioContext; out: AudioNode; melody: PeriodicWave; chord: PeriodicWave } | null = null;

function audio() {
  if (!shared) {
    const context = new AudioContext({ latencyHint: 'interactive' });
    // Several lines and a chord can sound at once; this keeps them from clipping.
    const limiter = context.createDynamicsCompressor();
    limiter.threshold.value = -14;
    limiter.ratio.value = 6;
    limiter.attack.value = 0.003;
    limiter.release.value = 0.2;
    limiter.connect(context.destination);
    const wave = (harmonics: number[]) => context.createPeriodicWave(new Float32Array([0, ...harmonics.map(() => 0)]), new Float32Array([0, ...harmonics]));
    shared = {
      context,
      out: limiter,
      // a clear, flute-like tone for the melody; a rounder, quieter one under it
      melody: wave([1, 0.42, 0.2, 0.09, 0.05, 0.02]),
      chord: wave([1, 0.2, 0.1, 0.03]),
    };
  }
  return shared;
}

const frequency = (pitch: number) => 440 * 2 ** ((pitch - 69) / 12);

export class Player {
  private readonly notes: PlayNote[];
  readonly duration: number;
  /** semitones added to every note as it is played */
  private readonly transpose: number;
  private offset = 0;
  private anchor = 0;
  private rate = 1;
  private chordsOn = true;
  private bus: GainNode | null = null;
  private next = 0;
  private timer: ReturnType<typeof setInterval> | null = null;
  private readonly onEnd: () => void;
  playing = false;

  constructor(playback: Playback, transpose: number, onEnd: () => void) {
    this.notes = playback.notes;
    this.duration = playback.duration;
    this.transpose = transpose;
    this.onEnd = onEnd;
  }

  /** Where the music is, in seconds of the score, by the audio clock. */
  get time(): number {
    if (!this.playing || !shared) return this.offset;
    return Math.min(this.duration, Math.max(this.offset, this.offset + (shared.context.currentTime - this.anchor) * this.rate));
  }

  /** Where the music being heard right now is: `time`, less the sound's way out. */
  get heard(): number {
    if (!this.playing || !shared) return this.offset;
    const { context } = shared;
    const delay = (context.outputLatency || 0) + (context.baseLatency || 0);
    // It waits where it is until the first sound is out.
    return Math.min(this.duration, Math.max(this.offset, this.offset + (context.currentTime - delay - this.anchor) * this.rate));
  }

  get speed(): number { return this.rate; }
  get chords(): boolean { return this.chordsOn; }

  async play(): Promise<void> {
    if (this.playing) return;
    const { context } = audio();
    if (context.state !== 'running') await context.resume();
    if (this.offset >= this.duration) this.offset = 0;
    this.playing = true;
    this.begin();
  }

  pause(): void {
    if (!this.playing) return;
    this.offset = this.time;
    this.playing = false;
    this.hush();
  }

  /** Jump to a moment of the score, playing on from there if it was playing. */
  seek(time: number): void {
    this.offset = Math.min(this.duration, Math.max(0, time));
    if (this.playing) this.begin();
  }

  setSpeed(rate: number): void {
    this.offset = this.time;
    this.rate = rate;
    if (this.playing) this.begin();
  }

  setChords(on: boolean): void {
    this.offset = this.time;
    this.chordsOn = on;
    if (this.playing) this.begin();
  }

  close(): void {
    this.playing = false;
    this.hush();
  }

  /** Start handing notes over from `offset`, a moment from now so the first is on time. */
  private begin(): void {
    this.hush();
    const { context, out } = audio();
    this.bus = context.createGain();
    this.bus.connect(out);
    this.anchor = context.currentTime + 0.06;
    this.next = this.notes.findIndex((n) => n.time >= this.offset - 1e-6);
    if (this.next < 0) this.next = this.notes.length;
    this.timer = setInterval(this.feed, TICK);
    document.addEventListener('visibilitychange', this.feed);
    this.feed();
  }

  /** Silence what was handed over and stop handing over. */
  private hush(): void {
    if (this.timer !== null) clearInterval(this.timer);
    this.timer = null;
    document.removeEventListener('visibilitychange', this.feed);
    const bus = this.bus;
    this.bus = null;
    if (!bus || !shared) return;
    const now = shared.context.currentTime;
    bus.gain.setValueAtTime(1, now);
    bus.gain.linearRampToValueAtTime(0, now + 0.03);
    setTimeout(() => bus.disconnect(), 120);
  }

  private feed = (): void => {
    if (!this.playing || !this.bus || !shared) return;
    const { context } = shared;
    const horizon = this.time + (document.hidden ? AHEAD_HIDDEN : AHEAD) * this.rate;
    while (this.next < this.notes.length && this.notes[this.next].time < horizon) {
      const note = this.notes[this.next++];
      if (note.chord && !this.chordsOn) continue;
      const at = this.anchor + (note.time - this.offset) / this.rate;
      // A timer that was held up can deliver a note late; a note is never
      // played off its beat, so a late one is left out.
      if (at < context.currentTime - 0.005) continue;
      this.sound(note, Math.max(at, context.currentTime), note.duration / this.rate);
    }
    if (this.time >= this.duration) {
      this.playing = false;
      this.offset = 0;
      this.hush();
      this.onEnd();
    }
  };

  private sound(note: PlayNote, at: number, length: number): void {
    const { context, melody, chord } = shared!;
    const osc = context.createOscillator();
    const gain = context.createGain();
    osc.setPeriodicWave(note.chord ? chord : melody);
    osc.frequency.value = frequency(note.pitch + this.transpose);
    const peak = (note.chord ? 0.075 : 0.3) * (0.4 + 0.6 * note.velocity);
    const attack = note.chord ? 0.02 : 0.012;
    const release = note.chord ? 0.09 : 0.05;
    const end = at + Math.max(length, attack + 0.01);
    gain.gain.setValueAtTime(0, at);
    gain.gain.linearRampToValueAtTime(peak, at + attack);
    // a chord fades like a plucked string; a melody note is held like a breath
    gain.gain.setTargetAtTime(peak * (note.chord ? 0.35 : 0.8), at + attack, note.chord ? 0.5 : 0.12);
    gain.gain.setTargetAtTime(0, end, release / 4);
    osc.connect(gain).connect(this.bus!);
    osc.start(at);
    osc.stop(end + release);
    osc.onended = () => gain.disconnect();
  }
}
