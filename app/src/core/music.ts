// Instrument keys, transposition intervals and key names.
// A port of desktop/src/musescore_utils/music.py.

export type Key = 'C' | 'Bb' | 'Eb';

export interface Instrument {
  key: Key;
  /** semitones the WRITTEN note sits above concert pitch */
  offset: number;
  /** goes in the score title, e.g. "Bb - Sax Tenor" */
  label: string;
  /** the library folder name the desktop tool files this key under */
  folder: string;
}

export const INSTRUMENTS: Record<Key, Instrument> = {
  C: { key: 'C', offset: 0, label: 'C - Flauta', folder: 'Dó' },
  Bb: { key: 'Bb', offset: 2, label: 'Bb - Sax Tenor', folder: 'Si Bemol' },
  Eb: { key: 'Eb', offset: 9, label: 'Eb - Sax Alto', folder: 'Mi Bemol' },
};

export const KEYS: Key[] = ['C', 'Bb', 'Eb'];

/**
 * The scores a song can be made into: one per instrument, plus one whose key
 * is always C, whatever key the song is in.  That last one is not for a C
 * instrument - it moves the music itself, so it opens with no sharps or flats.
 */
export type PartId = Key | 'Tom C';
export const IN_C = 'Tom C';
export const PART_IDS: PartId[] = [...KEYS, IN_C];

export interface PartInfo {
  /** in the score title and on the export sheet */
  label: string;
  /** what the tab says after the bold key, if anything */
  detail: string;
  folder: string;
}

const instrumentPart = ({ label, folder }: Instrument): PartInfo => ({ label, detail: label.split(' - ')[1], folder });
export const PARTS: Record<PartId, PartInfo> = {
  C: instrumentPart(INSTRUMENTS.C),
  Bb: instrumentPart(INSTRUMENTS.Bb),
  Eb: instrumentPart(INSTRUMENTS.Eb),
  [IN_C]: { label: IN_C, detail: '', folder: IN_C },
};

const MAJOR_BY_FIFTHS: Record<number, string> = {
  [-7]: 'Cb', [-6]: 'Gb', [-5]: 'Db', [-4]: 'Ab', [-3]: 'Eb', [-2]: 'Bb', [-1]: 'F',
  0: 'C', 1: 'G', 2: 'D', 3: 'A', 4: 'E', 5: 'B', 6: 'F#', 7: 'C#',
};
const MINOR_BY_FIFTHS: Record<number, string> = {
  [-7]: 'Ab', [-6]: 'Eb', [-5]: 'Bb', [-4]: 'F', [-3]: 'C', [-2]: 'G', [-1]: 'D',
  0: 'A', 1: 'E', 2: 'B', 3: 'F#', 4: 'C#', 5: 'G#', 6: 'D#', 7: 'A#',
};

const mod = (n: number, m: number) => ((n % m) + m) % m;

/** Fold an interval into the -5..+6 window, i.e. the closest octave. */
export function nearestOctave(semitones: number): number {
  const m = mod(semitones, 12);
  return m > 6 ? m - 12 : m;
}

/** Semitones to move a part written for `from` so it reads right for `to`. */
export function semitonesBetween(from: Key, to: Key): number {
  return nearestOctave(INSTRUMENTS[to].offset - INSTRUMENTS[from].offset);
}

/**
 * The instrument a line is written for, from how far below the page it sounds
 * (a tenor sax: -14).  Anything but a Bb or an Eb instrument counts as C.
 */
export function keyOfTransposition(chromatic: number): Key {
  const below = mod(-chromatic, 12);
  return below === 2 ? 'Bb' : below === 9 ? 'Eb' : 'C';
}

/** Semitones to move a score with this key signature so that it has none. */
export function semitonesToC(fifths: number): number {
  return nearestOctave(-7 * fifths);
}

/** How a transposition moves the key signature, in fifths (sharps positive). */
export function fifthsDelta(semitones: number): number {
  return mod(7 * semitones + 6, 12) - 6;
}

/** Keep a key signature inside the 7 flats .. 7 sharps MuseScore can draw. */
export function foldFifths(fifths: number): number {
  while (fifths > 7) fifths -= 12;
  while (fifths < -7) fifths += 12;
  return fifths;
}

/** (3, true) -> "F#m". */
export function keyName(fifths: number, minor = false): string {
  const f = foldFifths(fifths);
  return minor ? MINOR_BY_FIFTHS[f] + 'm' : MAJOR_BY_FIFTHS[f];
}

export function titleSuffix(part: PartId): string {
  return `(${PARTS[part].label})`;
}

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** "Deu samba (Bb - Sax Tenor)" -> "Deu samba". Also drops a bare "(Bb)". */
export function stripTitleSuffix(title: string): string {
  const labels = PART_IDS.map((id) => escapeRe(PARTS[id].label)).join('|');
  const pattern = new RegExp(`\\s*\\(\\s*(?:${labels}|C|Bb|Eb)\\s*\\)\\s*$`, 'i');
  let out = title;
  for (;;) {
    const stripped = out.replace(pattern, '');
    if (stripped === out) return out.trim();
    out = stripped;
  }
}
