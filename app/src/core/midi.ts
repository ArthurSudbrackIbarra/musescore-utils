// Reads the notes out of a standard MIDI file: the engine writes one for a
// part with its repeats played out, which is exactly what a player needs.

export interface MidiNote {
  /** seconds from the start of the piece */
  time: number;
  /** seconds */
  duration: number;
  /** MIDI pitch, 60 = middle C */
  pitch: number;
  /** 0..1 */
  velocity: number;
  /** MIDI channel, 0..15: the engine gives each sound of an instrument its own */
  channel: number;
}

interface Tempo { tick: number; microsPerQuarter: number }
interface RawNote { start: number; end: number; pitch: number; velocity: number; channel: number }

/** The notes of a MIDI file in the order they start, and how long the piece is. */
export function readMidi(bytes: Uint8Array): { notes: MidiNote[]; duration: number } {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const tag = (at: number) => String.fromCharCode(bytes[at], bytes[at + 1], bytes[at + 2], bytes[at + 3]);
  if (bytes.length < 14 || tag(0) !== 'MThd') throw new Error('This is not a MIDI file.');
  const division = view.getUint16(12);
  if (division & 0x8000) throw new Error('MIDI files timed in frames are not supported.');

  const tempos: Tempo[] = [];
  const raw: RawNote[] = [];
  let lastTick = 0;
  let at = 8 + view.getUint32(4);
  while (at + 8 <= bytes.length) {
    const length = view.getUint32(at + 4);
    const end = at + 8 + length;
    if (tag(at) === 'MTrk') {
      let p = at + 8;
      let tick = 0;
      let status = 0;
      const sounding = new Map<number, RawNote[]>();
      const variable = () => {
        let value = 0;
        for (;;) {
          const byte = bytes[p++];
          value = (value << 7) | (byte & 0x7f);
          if (!(byte & 0x80)) return value;
        }
      };
      while (p < end) {
        tick += variable();
        let first = bytes[p];
        if (first & 0x80) { status = first; p++; first = bytes[p]; }
        if (status === 0xff) {
          const type = bytes[p++];
          const size = variable();
          if (type === 0x51 && size === 3) tempos.push({ tick, microsPerQuarter: (bytes[p] << 16) | (bytes[p + 1] << 8) | bytes[p + 2] });
          p += size;
        } else if (status === 0xf0 || status === 0xf7) {
          p += variable();
        } else {
          const kind = status & 0xf0;
          const key = ((status & 0x0f) << 8) | first;
          const second = kind === 0xc0 || kind === 0xd0 ? 0 : bytes[p + 1];
          p += kind === 0xc0 || kind === 0xd0 ? 1 : 2;
          if (kind === 0x90 && second > 0) {
            const note = { start: tick, end: tick, pitch: first, velocity: second / 127, channel: status & 0x0f };
            raw.push(note);
            sounding.set(key, [...(sounding.get(key) ?? []), note]);
          } else if (kind === 0x80 || kind === 0x90) {
            const note = sounding.get(key)?.shift();
            if (note) note.end = tick;
          }
        }
        lastTick = Math.max(lastTick, tick);
      }
    }
    at = end;
  }

  // Ticks to seconds, through every change of tempo.
  tempos.sort((a, b) => a.tick - b.tick);
  if (!tempos.length || tempos[0].tick > 0) tempos.unshift({ tick: 0, microsPerQuarter: 500_000 });
  const starts: number[] = [0];
  for (let i = 1; i < tempos.length; i++) {
    starts.push(starts[i - 1] + ((tempos[i].tick - tempos[i - 1].tick) * tempos[i - 1].microsPerQuarter) / division / 1e6);
  }
  const seconds = (tick: number) => {
    let i = tempos.length - 1;
    while (i > 0 && tempos[i].tick > tick) i--;
    return starts[i] + ((tick - tempos[i].tick) * tempos[i].microsPerQuarter) / division / 1e6;
  };

  const notes = raw
    .filter((n) => n.end > n.start)
    .map((n) => ({ time: seconds(n.start), duration: seconds(n.end) - seconds(n.start), pitch: n.pitch, velocity: n.velocity, channel: n.channel }))
    .sort((a, b) => a.time - b.time || a.pitch - b.pitch);
  return { notes, duration: seconds(lastTick) };
}
