// A song: one imported score plus the choices made about it.  The three parts
// are always derived from this, never edited one after another.

import {
  IN_C, PARTS, PART_IDS, type Key, type PartId, fifthsDelta, semitonesBetween, semitonesToC, stripTitleSuffix, titleSuffix,
} from './music';
import { packMscz, type BaseScore } from './mscz';
import { applyHouseStyle, DEFAULT_STAFF_SPACE } from './style';
import {
  COLLECTIVE_COMPOSER, collectiveSubtitle, lyricistFor, parseKeyText, partFileName, titleCase,
} from './texts';
import type { Paint } from './paint';
import { buildPart, readScore, type FrameTexts, type SectionMark } from './transform';

export type PianoMode = 'c' | 'all' | 'none';

export interface Song {
  id: string;
  /** SONG_VERSION when it was saved; none on songs older than that */
  version?: number;
  createdAt: number;
  updatedAt: number;
  /** the file it was imported from */
  sourceName: string;
  /** the instrument the imported score is written for */
  sourceKey: Key;
  /** song name, without any "(Bb - Sax Tenor)" */
  name: string;
  collective: boolean;
  subtitle: string;
  composer: string;
  /** lyricist lines kept above the key: the style of the piece, a "Forma:" line */
  notes: string;
  minor: boolean;
  /** state the key as a relative pair, "Am/C" */
  dual: boolean;
  pianoMode: PianoMode;
  targets: PartId[];
  marks: SectionMark[];
  /** painted bar backgrounds; drawn over the pages, so changing them makes no part again */
  paint?: Paint;
  /** staff space in inches; songs saved before this could be set have none */
  staffSpace?: number;
  /** how the song is played back, as last set in the player; the same for all its parts */
  player?: { speed?: number; chords?: boolean };
  /** opening key signature of the imported score, in fifths */
  fifths: number;
  measures: number;
  base: BaseScore;
}

export interface PartPlan {
  key: PartId;
  semitones: number;
  piano: boolean;
  texts: FrameTexts;
  /** the key this part is written in, as its "Tom:" line states it */
  tom: string;
  fileName: string;
}

export function newSong(base: BaseScore, sourceName: string, id: string, now: number): Song {
  const facts = readScore(base.mscx);
  const keyText = parseKeyText(facts.texts.lyricist);
  const fromFile = sourceName.replace(/\.[^.]+$/, '').replace(/[-_]+/g, ' ');
  const name = stripTitleSuffix(facts.texts.title) || fromFile;
  return {
    id,
    version: SONG_VERSION,
    createdAt: now,
    updatedAt: now,
    sourceName,
    sourceKey: facts.writtenFor,
    name: titleCase(name),
    collective: false,
    subtitle: facts.texts.subtitle,
    composer: facts.texts.composer,
    notes: keyText.keep.join('\n'),
    minor: keyText.minor ?? false,
    dual: keyText.dual,
    pianoMode: 'c',
    targets: [...PART_IDS],
    marks: facts.marks,
    fifths: facts.fifths,
    measures: facts.measures,
    base,
  };
}

const SONG_VERSION = 2;

/** Bring a stored song up to date: 2 added the score that is always in C. */
export function upgradeSong(song: Song): Song {
  if ((song.version ?? 1) >= SONG_VERSION) return song;
  return { ...song, version: SONG_VERSION, targets: [...song.targets.filter((id) => id !== IN_C), IN_C] };
}

export const staffSpaceOf = (song: Song): number => song.staffSpace ?? DEFAULT_STAFF_SPACE;

/** The player's speed, as a share of the written tempo. */
export const MIN_PLAY_SPEED = 0.4;
export const MAX_PLAY_SPEED = 1.5;
/** A speed within the player's limits and a whole number of percent; the written tempo when it is no number. */
export function playSpeed(value: number | undefined): number {
  if (value === undefined || !Number.isFinite(value)) return 1;
  return Math.min(MAX_PLAY_SPEED, Math.max(MIN_PLAY_SPEED, Math.round(value * 100) / 100));
}
/** The speed this song was last played at, and whether its chords were heard. */
export const playSpeedOf = (song: Song): number => playSpeed(song.player?.speed);
export const playChordsOf = (song: Song): boolean => song.player?.chords ?? true;

/** Switch the collective-composition texts on, keeping the subtitle's date. */
export function withCollective(song: Song, on: boolean): Song {
  if (!on) return { ...song, collective: false };
  return { ...song, collective: true, subtitle: collectiveSubtitle(song.subtitle), composer: COLLECTIVE_COMPOSER };
}

export function planPart(song: Song, key: PartId): PartPlan {
  const semitones = key === IN_C ? semitonesToC(song.fifths) : semitonesBetween(song.sourceKey, key);
  const fifths = song.fifths + fifthsDelta(semitones);
  const keep = song.notes.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  const lyricist = lyricistFor(keep, fifths, song.minor, song.dual);
  return {
    key,
    semitones,
    piano: song.pianoMode === 'all' || (song.pianoMode === 'c' && key === 'C'),
    texts: {
      title: `${song.name.trim()} ${titleSuffix(key)}`,
      subtitle: song.subtitle,
      composer: song.composer,
      lyricist,
    },
    tom: lyricist.split('\n').pop()!,
    fileName: partFileName(key, song.name, song.collective),
  };
}

/** The finished part as a MuseScore file, ready for the engine to lay out. */
export function buildPartFile(song: Song, key: PartId): Uint8Array {
  const plan = planPart(song, key);
  return packMscz({
    mscx: buildPart(song.base.mscx, {
      semitones: plan.semitones,
      piano: plan.piano,
      texts: plan.texts,
      marks: song.marks,
    }),
    mss: applyHouseStyle(song.base.mss, staffSpaceOf(song)),
  });
}

// Raised when parts made by an earlier version of the app have to be made
// again: 2 came with the pin mark and with the staves being recorded, 3 with
// the pin's thicker line.
const PART_VERSION = 4;

/** Changes whenever a part would come out different, so renders can be reused. */
export function partFingerprint(song: Song, key: PartId): string {
  const plan = planPart(song, key);
  return JSON.stringify([plan.semitones, plan.piano, plan.texts, song.marks, song.base.mscx.length, PARTS[key].label, staffSpaceOf(song), PART_VERSION]);
}
