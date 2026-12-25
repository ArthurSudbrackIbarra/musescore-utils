// What the four frame texts say, and how files are named.
// A port of the text rules in desktop/src/musescore_utils/score_file.py and cli.py.

import { keyName } from './music';

export const COLLECTIVE_COMPOSER = 'Oficina de Choro';
export const COLLECTIVE_SUBTITLE = 'Composição Coletiva';
export const COLLECTIVE_PREFIX = '(Composição Coletiva) ';
export const TOM_PREFIX = 'Tom: ';

// A date anywhere in a text: "20/04/2026", "15-7-26", "1.5.2026".
const DATE_RE = /(?<![0-9])\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{2,4}(?![0-9])/;
// A lyricist line that states the key, e.g. "Tom: A" or "Tom - F#m".
const KEY_LINE_RE = /^\s*tom\s*[:-]/i;
// One key, or the relative pair: "Bm", "F#", "Bm/D", "E/C#m".  Case matters.
const KEY = '[A-G][#b]?(?:m|min|menor)?';
const KEYS_RE = new RegExp(`(${KEY})(\\s*/\\s*(${KEY}))?`);
// The older convention, style and key on one line: "Samba-Choro (E)".
const KEY_IN_PARENS_RE = new RegExp(`\\(\\s*(${KEY})(\\s*/\\s*(${KEY}))?\\s*\\)[\\s_]*$`);
const MINOR_SUFFIX_RE = /(?:m|min|menor)$/;

/** The first date in a text, verbatim. */
export function findDate(text: string): string {
  const found = DATE_RE.exec(text || '');
  return found ? found[0].trim() : '';
}

/** "Composição Coletiva", keeping the date the old subtitle carried. */
export function collectiveSubtitle(existing: string): string {
  const date = findDate(existing);
  return date ? `${COLLECTIVE_SUBTITLE} ${date}` : COLLECTIVE_SUBTITLE;
}

export interface KeyText {
  /** lines to keep above the key, with any key statement taken out of them */
  keep: string[];
  /** whether the key they gave was minor (null when they gave none at all) */
  minor: boolean | null;
  /** whether they gave the relative major and minor together */
  dual: boolean;
}

/** Split a lyricist text into what to keep and how it states the key. */
export function parseKeyText(text: string): KeyText {
  const keep: string[] = [];
  let minor: boolean | null = null;
  let dual = false;
  for (const raw of (text || '').split(/\r?\n/)) {
    let line = raw.trim();
    if (!line) continue;
    let keys: RegExpExecArray | null;
    if (KEY_LINE_RE.test(line)) {
      keys = KEYS_RE.exec(line.replace(KEY_LINE_RE, '')); // a key statement: drop the whole line
    } else {
      keys = KEY_IN_PARENS_RE.exec(line);
      if (keys) line = line.slice(0, keys.index).trim();
      if (line) keep.push(line);
    }
    if (keys && minor === null) {
      minor = MINOR_SUFFIX_RE.test(keys[1]);
      dual = Boolean(keys[2]);
    }
  }
  return { keep, minor, dual };
}

/** The key as the score states keys: "F", "Dm", or "F/Dm". */
export function tomFor(fifths: number, minor: boolean, dual: boolean): string {
  let key = keyName(fifths, minor);
  if (dual) key += '/' + keyName(fifths, !minor);
  return key;
}

/** The whole lyricist text for a part written in this key. */
export function lyricistFor(keep: string[], fifths: number, minor: boolean, dual: boolean): string {
  return [...keep, TOM_PREFIX + tomFor(fifths, minor, dual)].join('\n');
}

/** Their folder convention: every word capitalised, accents preserved. */
export function titleCase(name: string): string {
  return name.replace(/(^|[\s\-(/'])(\p{L})/gu, (_m, lead: string, letter: string) => lead + letter.toUpperCase());
}

/** File base name for one part, e.g. "(Bb) (Composição Coletiva) Deu Samba". */
export function partFileName(key: string, song: string, collective: boolean): string {
  const name = `(${key}) ${collective ? COLLECTIVE_PREFIX : ''}${titleCase(song.trim())}`;
  return name.replace(/[\\/:*?"<>|]/g, '').replace(/\s+/g, ' ').trim();
}
