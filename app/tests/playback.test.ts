import { describe, expect, it } from 'vitest';
import { readMidi } from '../src/core/midi';
import { buildFrames, buildPlayback, chordChannels, readOnsets, spotAt, timeOfMeasure } from '../src/core/playback';

/** A MIDI file with one track, from its events. */
function midiFile(events: number[][], division = 480): Uint8Array {
  const track = events.flat();
  const header = [0x4d, 0x54, 0x68, 0x64, 0, 0, 0, 6, 0, 1, 0, 1, division >> 8, division & 0xff];
  const length = [(track.length >> 24) & 0xff, (track.length >> 16) & 0xff, (track.length >> 8) & 0xff, track.length & 0xff];
  return new Uint8Array([...header, 0x4d, 0x54, 0x72, 0x6b, ...length, ...track]);
}
// a delta time of 480 ticks takes two bytes
const BEAT = [0x83, 0x60];

describe('reading a MIDI file', () => {
  const file = midiFile([
    [0, 0xff, 0x51, 3, 0x07, 0xa1, 0x20],     // 120 to the minute
    [0, 0xc0, 0],                             // a program change has one data byte
    [0, 0x90, 60, 80],                        // C on channel 0
    [...BEAT, 0x80, 60, 0],
    [0, 0xff, 0x51, 3, 0x0f, 0x42, 0x40],     // half as fast from the second beat
    [0, 0x91, 64, 127],                       // E on channel 1
    [0, 67, 100],                             // G with it, the status byte left out
    [...BEAT, 0x91, 64, 0],                   // a note-on at no velocity ends a note
    [0, 67, 0],
    [0, 0xff, 0x2f, 0],
  ]);

  it('gives each note its time in seconds, through a change of tempo', () => {
    const { notes, duration } = readMidi(file);
    expect(notes.map((n) => [n.time, n.duration, n.pitch, n.channel])).toEqual([[0, 0.5, 60, 0], [0.5, 1, 64, 1], [0.5, 1, 67, 1]]);
    expect(notes[1].velocity).toBe(1);
    expect(duration).toBe(1.5);
  });
  it('refuses what is not a MIDI file', () => {
    expect(() => readMidi(new Uint8Array([1, 2, 3]))).toThrow('not a MIDI file');
  });
});

const note = (x: number | null, duration: number, extra = '') =>
  `<note${x === null ? '' : ` default-x="${x}"`} default-y="0">${extra}<pitch><step>C</step><octave>5</octave></pitch><duration>${duration}</duration></note>`;

describe('reading where the notes are', () => {
  const xml = `<score-partwise><part-list><score-part id="P1"/></part-list>
    <part id="P1">
      <measure number="1" width="200"><attributes><divisions>2</divisions></attributes>
        ${note(40, 2)}${note(40, 2, '<chord/>')}${note(70, 0, '<grace/>').replace('<duration>0</duration>', '')}${note(90, 1)}${note(140, 1)}
        <backup><duration>4</duration></backup>${note(42, 4)}
      </measure>
      <measure number="2" width="100"><note><rest measure="yes"/><duration>4</duration></note></measure>
    </part>
    <part id="P2">
      <measure number="1" width="200"><attributes><divisions>4</divisions></attributes>${note(38, 4)}${note(88, 2)}${note(115, 2)}</measure>
      <measure number="2" width="100">${note(30, 8)}</measure>
    </part></score-partwise>`;

  it('merges the lines into the moments something starts', () => {
    const [first, second] = readOnsets(xml);
    expect(first).toEqual({ width: 200, quarters: 2, onsets: [{ at: 0, x: 38 }, { at: 0.5, x: 88 }, { at: 0.75, x: 115 }] });
    // a rest as long as the measure counts as its left edge, whatever the other line has there
    expect(second).toEqual({ width: 100, quarters: 2, onsets: [{ at: 0, x: 0 }] });
  });
});

describe('the path of the playhead', () => {
  // two measures on one line, the third on the next; the first two are repeated
  const measures = [
    { measure: 1, page: 0, x: 100, y: 500, width: 400, height: 100 },
    { measure: 2, page: 0, x: 500, y: 500, width: 400, height: 100 },
    { measure: 3, page: 0, x: 100, y: 800, width: 800, height: 100 },
  ];
  const onsets = [
    { width: 200, quarters: 2, onsets: [{ at: 0, x: 50 }, { at: 0.5, x: 150 }] },
    { width: 200, quarters: 2, onsets: [{ at: 0, x: 50 }] },
    { width: 400, quarters: 2, onsets: [{ at: 0.5, x: 200 }] },
  ];
  const starts = [1, 2, 1, 2, 3].map((measure, i) => ({ measure, time: i }));
  // the file ends with the last note, half a second into the last measure
  const frames = buildFrames(measures, starts, onsets, 4.5, 10);

  it('stands on each note when it sounds', () => {
    expect(frames.map((f) => [f.time, f.x])).toEqual([
      [0, 210], [0.5, 410], [1, 610], [2, 210], [2.5, 410], [3, 610], [4, 100], [4.5, 510],
    ]);
  });
  it('glides to the next note, or to the end of the measure when the music goes elsewhere', () => {
    expect(frames.map((f) => f.toX)).toEqual([410, 610, 900, 410, 610, 900, 510, 900]);
    expect(spotAt(frames, 0.25, 5)).toEqual({ page: 0, x: 310, y: 500, height: 100, measure: 1 });
    expect(spotAt(frames, 1.5, 5)!.x).toBe(755);
    expect(spotAt(frames, 4.75, 5)).toMatchObject({ x: 705, y: 800, measure: 3 });
    expect(spotAt(frames, 99, 5)!.x).toBe(900);
    expect(spotAt([], 1, 5)).toBeNull();
  });
  it('knows when a measure is first played', () => {
    expect(timeOfMeasure(frames, 2)).toBe(1);
    expect(timeOfMeasure(frames, 9)).toBeNull();
  });
  it('tells the notes of the chord symbols from the melody', () => {
    const mscx = '<Part><Instrument><Channel><program value="0"/></Channel><Channel name="harmony"></Channel></Instrument></Part><Part><Instrument><Channel></Channel></Instrument></Part>';
    expect([...chordChannels(mscx)]).toEqual([1]);
    const midi = { duration: 1, notes: [0, 1, 2].map((channel) => ({ time: 0, duration: 1, pitch: 60, velocity: 0.5, channel })) };
    const made = buildPlayback(midi, chordChannels(mscx), measures, starts, '<score-partwise/>');
    expect(made.notes.map((n) => n.chord)).toEqual([false, true, false]);
    // with nothing known about the notes, the playhead still crosses each measure in its time
    expect(made.frames.length).toBe(5);
    expect(made.duration).toBe(4);
  });
});

describe('the recorded piano', () => {
  it('has a recording every three semitones, named as the files are', async () => {
    const { PIANO_SAMPLES } = await import('../src/core/piano');
    expect(PIANO_SAMPLES.map((s) => s.name).join(' ')).toBe('A1 C2 Ds2 Fs2 A2 C3 Ds3 Fs3 A3 C4 Ds4 Fs4 A4 C5 Ds5 Fs5 A5 C6 Ds6 Fs6 A6 C7');
    expect(PIANO_SAMPLES.find((s) => s.name === 'A4')!.pitch).toBe(69);
    expect(PIANO_SAMPLES.find((s) => s.name === 'C4')!.pitch).toBe(60);
  });
  it('plays a note from the nearest recording, at most a semitone away', async () => {
    const { sampleFor } = await import('../src/core/piano');
    expect(sampleFor(69)).toEqual({ name: 'A4', pitch: 69, rate: 1 });
    expect(sampleFor(70)).toMatchObject({ name: 'A4', rate: 2 ** (1 / 12) });
    expect(sampleFor(71)).toMatchObject({ name: 'C5', rate: 2 ** (-1 / 12) });
    for (let pitch = 33; pitch <= 96; pitch++) expect(Math.abs(12 * Math.log2(sampleFor(pitch).rate))).toBeLessThan(1.001);
    // beyond the ends, the last recording is stretched
    expect(sampleFor(21).name).toBe('A1');
    expect(sampleFor(108).name).toBe('C7');
  });
});
