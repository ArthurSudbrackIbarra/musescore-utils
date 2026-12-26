// The recorded piano: one note every three semitones from A1 to C7 (the
// Salamander Grand Piano, see public/piano/README.md).  A note in between is
// the nearest recording played a semitone faster or slower.

const NAMES = ['A', 'C', 'Ds', 'Fs'];

/** The recordings, lowest first: the file's name and the note it holds. */
export const PIANO_SAMPLES: { name: string; pitch: number }[] = Array.from({ length: 22 }, (_unused, i) => ({
  // A1 is MIDI 33; the octave number goes up at each C
  name: `${NAMES[i % 4]}${1 + Math.floor((i + 3) / 4)}`,
  pitch: 33 + 3 * i,
}));

/** The recording to play for a pitch, and how much faster (above 1) or slower to play it. */
export function sampleFor(pitch: number): { name: string; pitch: number; rate: number } {
  const index = Math.min(PIANO_SAMPLES.length - 1, Math.max(0, Math.round((pitch - PIANO_SAMPLES[0].pitch) / 3)));
  const sample = PIANO_SAMPLES[index];
  return { ...sample, rate: 2 ** ((pitch - sample.pitch) / 12) };
}
