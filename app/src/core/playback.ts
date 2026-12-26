// What it takes to play a part and to draw a playhead over it.
//
// The engine cannot be asked where each note is (the call for it crashes on any
// rest), so the two halves come from two of its exports:
//   - the MIDI file: when every note sounds, repeats played out;
//   - the MusicXML file: where every note sits in its measure, from the layout.
// They meet in the measures: the engine does say where each measure is on the
// page and when it starts.

import type { MidiNote } from './midi';
import type { MeasureSpot } from './paint';

export interface PlayNote {
  /** seconds from the start */
  time: number;
  duration: number;
  /** MIDI pitch as printed in this part */
  pitch: number;
  /** 0..1 */
  velocity: number;
  /** a note of a chord symbol, not of the melody */
  chord: boolean;
}

/** A moment the playhead has to be exactly somewhere: a note or a rest starting. */
export interface Frame {
  /** seconds from the start */
  time: number;
  page: number;
  /** in page units, like the measure boxes */
  x: number;
  /** where it has got to when the next frame starts */
  toX: number;
  /** the system it is on */
  y: number;
  height: number;
  measure: number;
}

export interface Playback {
  notes: PlayNote[];
  frames: Frame[];
  /** seconds */
  duration: number;
}

/** What starts where in one measure. */
export interface MeasureOnsets {
  /** the measure's width in the units `x` is in */
  width: number;
  /** its length in quarter notes */
  quarters: number;
  /** `at` is how far into the measure, 0..1; `x` is from the measure's left edge */
  onsets: { at: number; x: number }[];
}

const number = (text: string | undefined): number | null => {
  const value = Number(text);
  return text === undefined || text === '' || Number.isNaN(value) ? null : value;
};

/**
 * Read the engine's MusicXML export of a part: for every measure, each moment
 * something starts and where that is drawn.  Lines that sound together are
 * merged; a chord is one moment.
 */
export function readOnsets(xml: string): MeasureOnsets[] {
  const merged: { width: number; quarters: number; at: Map<number, number> }[] = [];
  for (const part of xml.match(/<part id=[\s\S]*?<\/part>/g) || []) {
    let divisions = 1;
    (part.match(/<measure[ >][\s\S]*?<\/measure>/g) || []).forEach((measure, index) => {
      divisions = number(/<divisions>([\d.]+)</.exec(measure)?.[1]) ?? divisions;
      const found: { tick: number; x: number | null }[] = [];
      let cursor = 0;
      let last = 0;
      let length = 0;
      for (const item of measure.match(/<(note|backup|forward)\b[\s\S]*?<\/\1>/g) || []) {
        const duration = number(/<duration>([\d.]+)</.exec(item)?.[1]) ?? 0;
        if (item.startsWith('<backup')) cursor -= duration;
        else if (item.startsWith('<forward')) cursor += duration;
        else if (!item.includes('<grace')) {
          if (!item.includes('<chord/>')) {
            last = cursor;
            cursor += duration;
          }
          // A rest that fills the measure is drawn in its middle; the playhead
          // crosses the measure instead.
          const whole = /<rest[^>]*measure="yes"/.test(item);
          found.push({ tick: last, x: whole ? 0 : number(/^<note[^>]*default-x="(-?[\d.]+)"/.exec(item)?.[1]) });
        }
        length = Math.max(length, cursor);
      }
      const slot = (merged[index] ??= { width: 0, quarters: 0, at: new Map() });
      slot.width ||= number(/^<measure[^>]*width="([\d.]+)"/.exec(measure)?.[1]) ?? 0;
      slot.quarters = Math.max(slot.quarters, length / divisions);
      if (length <= 0) return;
      for (const { tick, x } of found) {
        if (x === null) continue;
        const at = Math.round((tick / length) * 1e6) / 1e6;
        if (at >= 1) continue;
        slot.at.set(at, Math.min(slot.at.get(at) ?? Infinity, x));
      }
    });
  }
  return merged.map(({ width, quarters, at }) => ({
    width,
    quarters,
    onsets: [...at].map(([fraction, x]) => ({ at: fraction, x })).sort((a, b) => a.at - b.at),
  }));
}

/**
 * The channels of the MIDI file that carry chord symbols.  The score lists
 * the sounds of each instrument in the order the file numbers them.
 */
export function chordChannels(mscx: string): Set<number> {
  const found = new Set<number>();
  let channel = 0;
  for (const part of mscx.match(/<Part[ >][\s\S]*?<\/Part>/g) || []) {
    for (const sound of part.match(/<Channel[^>]*>/g) || []) {
      if (channel === 9) channel++; // kept for percussion
      if (/name="harmony"/.test(sound)) found.add(channel);
      channel++;
    }
  }
  return found;
}

export interface MeasureStart {
  /** the measure, counted from 1 */
  measure: number;
  /** seconds from the start; a repeated measure starts more than once */
  time: number;
}

/**
 * Put the playhead's path together.
 * `lead` is how far right of a note's left edge the playhead stands (half a notehead).
 */
export function buildFrames(
  measures: MeasureSpot[],
  starts: MeasureStart[],
  onsets: MeasureOnsets[],
  duration: number,
  lead = 0,
): Frame[] {
  const boxes = new Map(measures.map((m) => [m.measure, m]));
  const order = [...starts].sort((a, b) => a.time - b.time);
  const frames: Frame[] = [];
  const edges: number[] = [];
  order.forEach((start, k) => {
    const box = boxes.get(start.measure);
    if (!box) return;
    const here = onsets[start.measure - 1];
    let length = k + 1 < order.length ? order[k + 1].time - start.time : duration - start.time;
    if (k + 1 === order.length && k > 0) {
      // The file can end with its last note, before the last measure does:
      // that measure is as long as the tempo of the one before makes it.
      const before = onsets[order[k - 1].measure - 1];
      if (before?.quarters > 0 && here?.quarters > 0) length = ((start.time - order[k - 1].time) / before.quarters) * here.quarters;
    }
    // Nothing better known: as long as the measure before it.
    if (!(length > 0) && k > 0) length = start.time - order[k - 1].time;
    if (!(length > 0)) return;
    const edge = box.x + box.width;
    const scale = here && here.width > 0 ? box.width / here.width : 0;
    const marks = here && scale > 0 && here.onsets.length ? here.onsets : [{ at: 0, x: 0 }];
    const first = marks[0].at > 0 ? [{ at: 0, x: 0 }, ...marks] : marks;
    for (const mark of first) {
      const x = Math.min(edge, box.x + mark.x * scale + (mark.x > 0 ? lead : 0));
      frames.push({ time: start.time + mark.at * length, page: box.page, x, toX: edge, y: box.y, height: box.height, measure: start.measure });
      edges.push(edge);
    }
  });
  // Glide to the next note when it is further along the same system; otherwise
  // (the system ends, a repeat goes back) to the end of the measure.
  frames.forEach((frame, i) => {
    const next = frames[i + 1];
    const along = next && next.page === frame.page && Math.abs(next.y - frame.y) < 1 && next.x > frame.x;
    frame.toX = along ? next.x : edges[i];
  });
  return frames;
}

/** Everything a part needs to be played, from what the engine exports. */
export function buildPlayback(
  midi: { notes: MidiNote[]; duration: number },
  chords: Set<number>,
  measures: MeasureSpot[],
  starts: MeasureStart[],
  xml: string,
  lead = 0,
): Playback {
  const frames = buildFrames(measures, starts, readOnsets(xml), midi.duration, lead);
  const round = (value: number) => Math.round(value * 1e4) / 1e4;
  return {
    notes: midi.notes.map((n) => ({ time: round(n.time), duration: round(n.duration), pitch: n.pitch, velocity: round(n.velocity), chord: chords.has(n.channel) })),
    frames,
    duration: Math.max(midi.duration, frames.length ? frames[frames.length - 1].time : 0),
  };
}

export interface Spot { page: number; x: number; y: number; height: number; measure: number }

/** Where the playhead is at `time` seconds. */
export function spotAt(frames: Frame[], time: number, duration: number): Spot | null {
  if (!frames.length) return null;
  let low = 0;
  let high = frames.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (frames[middle].time <= time) low = middle;
    else high = middle - 1;
  }
  const frame = frames[low];
  const until = low + 1 < frames.length ? frames[low + 1].time : Math.max(duration, frame.time);
  const done = until > frame.time ? Math.min(1, Math.max(0, (time - frame.time) / (until - frame.time))) : 0;
  return { page: frame.page, x: frame.x + (frame.toX - frame.x) * done, y: frame.y, height: frame.height, measure: frame.measure };
}

/** When a measure is first played, or null if it never is. */
export function timeOfMeasure(frames: Frame[], measure: number): number | null {
  return frames.find((f) => f.measure === measure)?.time ?? null;
}
