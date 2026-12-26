// Turns the score the engine imported into one finished part.
//
// This is what the desktop tool did by clicking through MuseScore: Tools >
// Transpose, the Easy Colorful Notation plugin, the four frame texts and the
// hand-placed section marks.  Here it is all done on the score's XML (.mscx),
// which the engine then lays out and prints.

import { fifthsDelta, foldFifths, keyOfTransposition, nearestOctave, type Key } from './music';

// One spelling per pitch class.  Index = pitch % 12, value = MuseScore's tonal
// pitch class.  Sharps only: C C# D D# E F F# G G# A A# B.
const TPC_SHARPS = [14, 21, 16, 23, 18, 13, 20, 15, 22, 17, 24, 19];
// Piano mode: Eb instead of D#, Bb instead of A#; everything else stays sharp.
const TPC_PIANO = [14, 21, 16, 11, 18, 13, 20, 15, 22, 17, 12, 19];

// Notehead colour per pitch class, as the plugin paints them (a sharp is the
// lighter shade of its natural).  Enharmonics share a colour.
export const NOTE_COLORS = [
  '#bd2727', '#f63333', '#2e7d32', '#3ca241', '#a88f00', '#0c4c80',
  '#1272c0', '#bb630a', '#ea7c0d', '#0e8d9b', '#11b0c2', '#6122b3',
];

// Section mark colours.  A to D are the ones already in use; the rest were
// picked to stay apart from them and from each other.
export const MARK_COLORS: Record<string, string> = {
  A: '#b00000', B: '#0055ff', C: '#00963c', D: '#d400aa',
  E: '#e07800', F: '#00a0aa', G: '#7a4a1e', H: '#6a3cc8',
};
export const MARK_LETTERS = Object.keys(MARK_COLORS);
export const MARK_FALLBACK = '#404040';

export interface SectionMark {
  /** 1-based position of the measure in the score */
  measure: number;
  letter: string;
}

export interface FrameTexts {
  title: string;
  subtitle: string;
  composer: string;
  lyricist: string;
}

export interface ScoreFacts {
  texts: FrameTexts;
  /** opening key signature as written, in fifths */
  fifths: number;
  measures: number;
  /** section marks already drawn in the file (from an earlier part of ours) */
  marks: SectionMark[];
  /** the instrument the top line is set up for in the file */
  writtenFor: Key;
}

export interface PartOptions {
  /** how far to move every note, in semitones */
  semitones: number;
  piano: boolean;
  texts: FrameTexts;
  marks: SectionMark[];
}

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const colorAttrs = (hex: string) => {
  const [r, g, b] = rgb(hex);
  return `r="${r}" g="${g}" b="${b}" a="255"`;
};
const mod12 = (n: number) => ((n % 12) + 12) % 12;

export function escapeXml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/** MuseScore stores rich text: '<font size="8"/>Samba' -> 'Samba'. */
export function stripMarkup(text: string): string {
  return text
    .replace(/<[^>]+>/g, '')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, '&')
    .trim();
}

// --- finding things --------------------------------------------------------

const STAFF_RE = /<Staff id="\d+">[\s\S]*?<\/Staff>/g;
const MEASURE_RE = /<Measure[ >][\s\S]*?<\/Measure>/g;
const TEXT_ELEMENT_RE = /<(StaffText|SystemText)>[\s\S]*?<\/\1>\s*/g;
const FRAME_STYLES: Record<keyof FrameTexts, string[]> = {
  title: ['title'],
  subtitle: ['subtitle'],
  composer: ['composer'],
  lyricist: ['poet', 'lyricist'],
};

/** Run `edit` on every staff that holds music (not the staff definitions). */
function eachMusicStaff(xml: string, edit: (staff: string, index: number) => string): string {
  let index = 0;
  return xml.replace(STAFF_RE, (staff) => (staff.includes('<Measure') ? edit(staff, index++) : staff));
}

function elementText(element: string): string {
  const body = /<text>([\s\S]*?)<\/text>/.exec(element);
  return body ? stripMarkup(body[1]) : '';
}

/** The section mark a measure carries, if it has our "|" and letter texts. */
function markIn(measure: string): string | null {
  const texts = (measure.match(TEXT_ELEMENT_RE) || []).map(elementText);
  if (!texts.includes('|')) return null;
  return texts.find((t) => /^[A-Z]$/.test(t)) ?? null;
}

function withoutMarkTexts(measure: string): string {
  if (markIn(measure) === null && !(measure.match(TEXT_ELEMENT_RE) || []).some((e) => elementText(e) === '|')) {
    return measure;
  }
  return measure.replace(TEXT_ELEMENT_RE, (element) => {
    const text = elementText(element);
    return text === '|' || /^[A-Z]$/.test(text) ? '' : element;
  });
}

function keyOf(keySig: string): number | null {
  const found = /<(?:accidental|concertKey)>(-?\d+)</.exec(keySig);
  return found ? Number(found[1]) : null;
}

/**
 * How far below what is printed each line of the score sounds, top to bottom:
 * 0 for a flute, -2 for a Bb clarinet, -14 for a tenor sax.  The file says so
 * per instrument, and an instrument can have more than one staff.
 */
function staffTranspositions(xml: string): Map<string, number> {
  const found = new Map<string, number>();
  for (const part of xml.match(/<Part[ >][\s\S]*?<\/Part>/g) || []) {
    const chromatic = Number(/<transposeChromatic>(-?\d+)</.exec(part)?.[1] ?? 0);
    for (const staff of part.matchAll(/<Staff id="(\d+)">/g)) found.set(staff[1], chromatic);
  }
  return found;
}

function staffId(staff: string): string {
  return /^<Staff id="(\d+)">/.exec(staff)![1];
}

function openingKey(staff: string): number {
  const opening = /<KeySig>[\s\S]*?<\/KeySig>/.exec(MEASURE_RE.exec(staff)?.[0] || '');
  MEASURE_RE.lastIndex = 0;
  return (opening && keyOf(opening[0])) || 0;
}

/** What the imported score says about itself. */
export function readScore(xml: string): ScoreFacts {
  const texts: FrameTexts = { title: '', subtitle: '', composer: '', lyricist: '' };
  const vbox = /<VBox>[\s\S]*?<\/VBox>/.exec(xml);
  if (vbox) {
    for (const block of vbox[0].match(/<Text>[\s\S]*?<\/Text>/g) || []) {
      const style = /<style>(\w+)<\/style>/.exec(block)?.[1].toLowerCase();
      for (const kind of Object.keys(FRAME_STYLES) as (keyof FrameTexts)[]) {
        if (style && FRAME_STYLES[kind].includes(style) && !texts[kind]) texts[kind] = elementText(block);
      }
    }
  }
  if (!texts.title) {
    const meta = /<metaTag name="workTitle">([^<]*)</.exec(xml);
    if (meta) texts.title = stripMarkup(meta[1]);
  }

  let fifths = 0;
  let measures = 0;
  const marks: SectionMark[] = [];
  let writtenFor: Key = 'C';
  let seen = false;
  const transpositions = staffTranspositions(xml);
  eachMusicStaff(xml, (staff) => {
    if (seen) return staff;
    seen = true;
    const all = staff.match(MEASURE_RE) || [];
    measures = all.length;
    fifths = openingKey(staff);
    writtenFor = keyOfTransposition(transpositions.get(staffId(staff)) ?? 0);
    all.forEach((measure, i) => {
      const letter = markIn(measure);
      if (letter) marks.push({ measure: i + 1, letter });
    });
    return staff;
  });
  return { texts, fifths, measures, marks, writtenFor };
}

// --- building a part -------------------------------------------------------

// The pin, in staff spaces from the first note of the bar.  Its line is two
// strokes, one over the other: the "|" of a font is as thick as it is tall, so
// one stroke long enough to reach the disc would be too heavy.
const PIN_LINE = { size: 28, x: -1.87, y: [1.1, 2.65] };
const PIN_HEAD = { x: -2.31, y: -3 };

function markElements(letter: string): string {
  const color = colorAttrs(MARK_COLORS[letter] ?? MARK_FALLBACK);
  // A pin: a line down through the staff where the section starts, and its
  // letter in white on a filled disc on top of it.  They are texts, "|" and the
  // letter, which is also how a mark is recognised when a part is read back.
  const stroke = (y: number) =>
    `<SystemText><minDistance>-999</minDistance><size>${PIN_LINE.size}</size><color ${color}/>` +
    `<offset x="${PIN_LINE.x}" y="${y}"/><text><font size="${PIN_LINE.size}"/>|</text></SystemText>`;
  return (
    PIN_LINE.y.map(stroke).join('') +
    `<SystemText><minDistance>-999</minDistance><size>8</size><bold>1</bold><color r="255" g="255" b="255" a="255"/>` +
    `<offset x="${PIN_HEAD.x}" y="${PIN_HEAD.y}"/><frameType>2</frameType><framePadding>0.3</framePadding>` +
    `<frameWidth>0.1</frameWidth><frameFgColor ${color}/><frameBgColor ${color}/>` +
    `<text><b><font size="8"/>${escapeXml(letter)}</b></text></SystemText>`
  );
}

function frameBox(texts: FrameTexts): string {
  const order: [keyof FrameTexts, string][] = [
    ['title', 'title'], ['subtitle', 'subtitle'], ['composer', 'composer'], ['lyricist', 'poet'],
  ];
  const body = order
    .filter(([kind]) => texts[kind].trim())
    .map(([kind, style]) => `<Text><style>${style}</style><text>${escapeXml(texts[kind].trim())}</text></Text>`)
    .join('');
  return `<VBox><height>10</height>${body}</VBox>`;
}

function restyleNote(note: string, semitones: number, spelling: number[]): string {
  const pitch = Number(/<pitch>(-?\d+)</.exec(note)![1]) + semitones;
  const pc = mod12(pitch);
  let out = note
    .replace(/<color [^>]*\/>\s*/g, '')
    .replace(/<small>\d<\/small>\s*/g, '')
    .replace(/<headScheme>[^<]*<\/headScheme>\s*/g, '')
    .replace(/<tpc2>[^<]*<\/tpc2>\s*/g, '')
    // Accidentals are dropped so the engine works them out again for the new
    // pitch, spelling and key signature.
    .replace(/<Accidental>[\s\S]*?<\/Accidental>\s*/g, '')
    .replace(/<pitch>-?\d+<\/pitch>/, `<pitch>${pitch}</pitch>`)
    .replace(/<tpc>-?\d+<\/tpc>/, `<tpc>${spelling[pc]}</tpc>`);
  // A note that is tied into stays black and normal sized, as the plugin leaves it.
  const tiedInto = (out.match(/<Spanner type="Tie">[\s\S]*?<\/Spanner>/g) || []).some((s) => s.includes('<prev>'));
  if (tiedInto) return out;
  out = out.replace(
    '</Note>',
    `<small>1</small><headScheme>name-pitch</headScheme><color ${colorAttrs(NOTE_COLORS[pc])}/></Note>`,
  );
  return out;
}

/** Chord roots follow the key signature; keep them within single sharps and flats. */
function shiftTpc(tpc: number, by: number): number {
  let out = tpc + by;
  while (out > 26) out -= 12;
  while (out < 6) out += 12;
  return out;
}

/**
 * Two chord names the engine's MusicXML import reads differently from current
 * MuseScore: "m7(b5)()" (an empty pair of brackets) and "07" where MuseScore
 * writes the half-diminished sign alone.
 */
export function tidyChordName(name: string): string {
  const tidy = name.replace(/\(\)/g, '');
  return tidy === '07' ? '0' : tidy;
}

export function buildPart(xml: string, options: PartOptions): string {
  // A staff set up for a transposing instrument stores sounding pitches and
  // shows them shifted.  Fold that shift into ours and make the staff plain, so
  // what is stored is what is printed.  Only the notes are stored that way: its
  // key signatures and chord symbols are kept as written, so they move by
  // what was asked for and no more.
  //
  // A score can mix instruments (a flute line over a tenor sax line).  What is
  // asked for is counted from the top line as it is written; every other line
  // is first brought to read like the top one, so the whole part is in one key.
  const transpositions = staffTranspositions(xml);
  let top: number | null = null;
  const spelling = options.piano ? TPC_PIANO : TPC_SHARPS;
  const marks = new Map(options.marks.map((m) => [m.measure, m.letter]));

  let out = xml
    .replace(/<transpose(?:Chromatic|Diatonic)>[^<]*<\/transpose(?:Chromatic|Diatonic)>\s*/g, '')
    // Line breaks and stem directions copied from the source page fit that
    // page's small noteheads and original key, not ours.
    .replace(/<LayoutBreak>[\s\S]*?<\/LayoutBreak>\s*/g, '')
    .replace(/<StemDirection>[^<]*<\/StemDirection>\s*/g, '');

  let framed = false;
  out = eachMusicStaff(out, (plain, staffIndex) => {
    const chromatic = transpositions.get(staffId(plain)) ?? 0;
    top ??= chromatic;
    // as written, then to read like the top line, then what was asked for
    const written = options.semitones + nearestOctave(chromatic - top);
    const semitones = written - chromatic;
    const delta = fifthsDelta(written);
    const opening = openingKey(plain);
    const chordShift = foldFifths(opening + delta) - opening;
    const staff = plain
      .replace(/<Note>[\s\S]*?<\/Note>/g, (note) => restyleNote(note, semitones, spelling))
      .replace(/<KeySig>[\s\S]*?<\/KeySig>/g, (sig) =>
        sig.replace(/<(accidental|concertKey)>(-?\d+)<\/\1>/g, (_m, tag: string, v: string) =>
          `<${tag}>${foldFifths(Number(v) + delta)}</${tag}>`))
      .replace(/<Harmony>[\s\S]*?<\/Harmony>/g, (harmony) =>
        harmony
          .replace(/<(root|base)>(-?\d+)<\/\1>/g, (_m, tag: string, v: string) =>
            `<${tag}>${shiftTpc(Number(v), chordShift)}</${tag}>`)
          .replace(/<name>([^<]*)<\/name>/, (_m, name: string) => `<name>${tidyChordName(name)}</name>`));
    let number = 0;
    let body = staff.replace(MEASURE_RE, (measure) => {
      number += 1;
      let m = staffIndex === 0 ? withoutMarkTexts(measure) : measure;
      // C major is written as "no key signature", so one has to be added when
      // the part moves away from it.
      if (number === 1 && delta !== 0 && !/<KeySig>/.test(m)) {
        const sig = `<KeySig><accidental>${foldFifths(delta)}</accidental></KeySig>`;
        if (m.includes('<TimeSig>')) m = m.replace('<TimeSig>', sig + '<TimeSig>');
        else if (m.includes('</Clef>')) m = m.replace('</Clef>', '</Clef>' + sig);
        else m = m.replace(/<voice>/, '<voice>' + sig);
      }
      const letter = staffIndex === 0 ? marks.get(number) : undefined;
      if (letter) {
        m = m.replace(/<(Chord|Rest|Beam|Tuplet)>/, (first) => markElements(letter) + first);
      }
      return m;
    });
    if (staffIndex === 0) {
      const box = frameBox(options.texts);
      if (/<VBox>[\s\S]*?<\/VBox>/.test(body)) {
        body = body.replace(/<VBox>[\s\S]*?<\/VBox>/, box);
      } else {
        body = body.replace(/<Measure[ >]/, (first) => box + first);
      }
      framed = true;
    }
    return body;
  });
  if (!framed) throw new Error('This file has no staff with music in it.');
  return out;
}

/** The name of each line of the score, top to bottom ("" where it has none). */
export function staffNames(xml: string): string[] {
  const names: string[] = [];
  for (const part of xml.match(/<Part[ >][\s\S]*?<\/Part>/g) || []) {
    const name = stripMarkup(/<longName>([^<]*)</.exec(part)?.[1] || /<trackName>([^<]*)</.exec(part)?.[1] || '');
    for (const _staff of part.match(/<Staff id="\d+">/g) || []) names.push(name);
  }
  return names;
}
