// Plays a part with Web Audio: recordings of a piano, or, until those are
// loaded and whenever they cannot be, the browser's own synthesiser shaped to
// sound like one.  Either way there is one clock for the sound and the playhead.
//
// Notes are handed to the audio clock a little ahead of time, each to start at
// an exact moment on it.  The playhead reads the same clock, less the time the
// sound takes to leave the device, so what is seen is what is being heard.

import { PIANO_SAMPLES, sampleFor } from '../core/piano';
import type { PlayNote, Playback } from '../core/playback';

/** How far ahead notes are handed over, in seconds: more when timers are slowed down. */
const AHEAD = 0.3;
const AHEAD_HIDDEN = 3;
const TICK = 25;

interface Shared {
  context: AudioContext;
  out: AudioNode;
  /** the tone of a struck string, by register: fewer overtones the higher the note */
  strings: { below: number; wave: PeriodicWave }[];
}
let shared: Shared | null = null;

function audio(): Shared {
  if (!shared) {
    const context = new AudioContext({ latencyHint: 'interactive' });
    // Several lines and a chord can sound at once; this keeps them from
    // clipping.  It only catches the peaks: a lower threshold would make the
    // browser turn everything up to compensate, and clip after all.
    const limiter = context.createDynamicsCompressor();
    limiter.threshold.value = -6;
    limiter.knee.value = 6;
    limiter.ratio.value = 12;
    limiter.attack.value = 0.002;
    limiter.release.value = 0.15;
    limiter.connect(context.destination);
    // A piano string's overtones fall away steadily, the even ones a little weaker.
    const string = (overtones: number) => {
      const sine = new Float32Array(overtones + 1);
      for (let n = 1; n <= overtones; n++) sine[n] = (n % 2 ? 1 : 0.7) / n ** 1.15;
      return context.createPeriodicWave(new Float32Array(overtones + 1), sine);
    };
    shared = {
      context,
      out: limiter,
      strings: [{ below: 52, wave: string(20) }, { below: 72, wave: string(12) }, { below: 84, wave: string(7) }, { below: 128, wave: string(4) }],
    };
  }
  return shared;
}

interface Recording {
  /** the first seconds of the note, from just before the hammer lands */
  buffer: AudioBuffer;
  /** what brings its loudest moment to full scale */
  gain: number;
}
let piano: Map<number, Recording> | null = null;
let loading: Promise<boolean> | null = null;

/** How much of a recording is kept, in seconds: they run to 20, a note never does. */
const KEEP = 5;
const FADE = 0.5;
/** What is kept before the hammer lands, so the note does not start with a click. */
const LEAD = 0.002;

async function record(name: string, context: AudioContext): Promise<Recording> {
  const response = await fetch(new URL(`piano/${name}.mp3`, document.baseURI));
  if (!response.ok) throw new Error(`${name}: ${response.status}`);
  const decoded = await context.decodeAudioData(await response.arrayBuffer());
  const rate = decoded.sampleRate;
  // one channel is plenty for a phone, and half the memory
  const whole = new Float32Array(decoded.length);
  for (let channel = 0; channel < decoded.numberOfChannels; channel++) {
    const data = decoded.getChannelData(channel);
    for (let i = 0; i < data.length; i++) whole[i] += data[i] / decoded.numberOfChannels;
  }
  let peak = 0;
  for (let i = 0; i < whole.length; i++) peak = Math.max(peak, Math.abs(whole[i]));
  if (!(peak > 0)) throw new Error(`${name}: silent`);
  // An mp3 starts with a little silence.  The note has to start with the hammer.
  let first = 0;
  while (Math.abs(whole[first]) < peak * 0.05) first++;
  const from = Math.max(0, first - Math.round(LEAD * rate));
  const length = Math.min(whole.length - from, Math.round(KEEP * rate));
  const buffer = context.createBuffer(1, length, rate);
  const kept = buffer.getChannelData(0);
  kept.set(whole.subarray(from, from + length));
  const fade = Math.min(length, Math.round(FADE * rate));
  for (let i = 0; i < fade; i++) kept[length - 1 - i] *= i / fade;
  return { buffer, gain: 1 / peak };
}

/**
 * Fetch the piano recordings, once.  Resolves to whether there is a piano: all
 * of them or none, so a tune never mixes the two sounds.  If they could not be
 * had, the next call tries again.
 */
export function preparePiano(): Promise<boolean> {
  loading ??= (async () => {
    try {
      const { context } = audio();
      const all = await Promise.all(PIANO_SAMPLES.map((sample) => record(sample.name, context)));
      piano = new Map(PIANO_SAMPLES.map((sample, i) => [sample.pitch, all[i]]));
      return true;
    } catch (cause) {
      console.warn('No piano recordings, the built-in sound is used instead:', cause);
      return false;
    }
  })().then((there) => {
    if (!there) loading = null;
    return there;
  });
  return loading;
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
  /** the recordings, for the stretch of music being handed over; null for the built-in sound */
  private recorded: Map<number, Recording> | null = null;
  private readonly onEnd: () => void;
  /** Play was pressed and nothing has taken it back since: it may still be waiting for the sound */
  private wanted = false;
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
    if (this.playing || this.wanted) return;
    this.wanted = true;
    const { context } = audio();
    if (context.state !== 'running') await context.resume();
    // Wait a moment for the piano if it is still on its way; not for long.
    await Promise.race([preparePiano(), new Promise((resolve) => setTimeout(resolve, 2000))]);
    // Pause or Done may have been pressed while it waited.
    if (!this.wanted) return;
    this.wanted = false;
    if (this.offset >= this.duration) this.offset = 0;
    this.playing = true;
    this.begin();
  }

  pause(): void {
    this.wanted = false;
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
    this.wanted = false;
    this.playing = false;
    this.hush();
  }

  /** Start handing notes over from `offset`, a moment from now so the first is on time. */
  private begin(): void {
    this.hush();
    const { context, out } = audio();
    this.bus = context.createGain();
    this.bus.connect(out);
    this.recorded = piano;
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
      const start = Math.max(at, context.currentTime);
      if (this.recorded) this.strike(this.recorded, note, start, note.duration / this.rate);
      else this.sound(note, start, note.duration / this.rate);
    }
    if (this.time >= this.duration) {
      this.playing = false;
      this.offset = 0;
      this.hush();
      this.onEnd();
    }
  };

  /** One note from the recordings: the nearest one, retuned, and damped when the note ends. */
  private strike(recorded: Map<number, Recording>, note: PlayNote, at: number, length: number): void {
    const { context } = shared!;
    const sample = sampleFor(note.pitch + this.transpose);
    const recording = recorded.get(sample.pitch)!;
    const damper = 0.06;
    const end = at + Math.max(length, 0.05);
    const gain = context.createGain();
    gain.gain.setValueAtTime(recording.gain * (note.chord ? 0.25 : 0.6) * (0.35 + 0.65 * note.velocity), at);
    gain.gain.setTargetAtTime(0, end, damper);
    const source = context.createBufferSource();
    source.buffer = recording.buffer;
    source.playbackRate.value = sample.rate;
    source.connect(gain).connect(this.bus!);
    source.start(at);
    source.stop(end + damper * 6);
    source.onended = () => gain.disconnect();
  }

  /**
   * One note from the built-in sound, as a piano gives it: struck at once and bright, then dying away
   * and mellowing on its own, the lower the longer, and damped when it ends.
   */
  private sound(note: PlayNote, at: number, length: number): void {
    const { context, strings } = shared!;
    const pitch = note.pitch + this.transpose;
    const hertz = frequency(pitch);
    // what reaches the ear is twice this at most: two strings sound together
    const level = (note.chord ? 0.08 : 0.19) * (0.35 + 0.65 * note.velocity);
    const ring = Math.min(2.6, Math.max(0.3, 1.7 * 2 ** ((60 - pitch) / 16)));
    const strike = 0.004;
    const end = at + Math.max(length, 0.05);
    const damper = 0.045;

    const tone = context.createBiquadFilter();
    tone.type = 'lowpass';
    tone.Q.value = 0.4;
    tone.frequency.setValueAtTime(Math.min(14000, hertz * (note.chord ? 6 : 10)), at);
    tone.frequency.setTargetAtTime(Math.min(9000, hertz * 2.5), at + strike, ring * 0.22);

    const gain = context.createGain();
    gain.gain.setValueAtTime(0, at);
    gain.gain.linearRampToValueAtTime(level, at + strike);
    gain.gain.setTargetAtTime(0, at + strike, ring);
    gain.gain.setTargetAtTime(0, end, damper);
    tone.connect(gain).connect(this.bus!);

    // two strings a hair apart, as on a piano: their slow beating is its shimmer
    const wave = strings.find((s) => pitch < s.below)!.wave;
    const stop = end + damper * 6;
    for (const cents of [-2.5, 2.5]) {
      const osc = context.createOscillator();
      osc.setPeriodicWave(wave);
      osc.frequency.value = hertz;
      osc.detune.value = cents;
      osc.connect(tone);
      osc.start(at);
      osc.stop(stop);
      if (cents > 0) osc.onended = () => gain.disconnect();
    }
  }
}
