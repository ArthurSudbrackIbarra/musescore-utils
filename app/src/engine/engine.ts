// MuseScore's own engraving engine, compiled to WebAssembly (the webmscore
// package).  index.html loads it with a <script>, which defines `WebMscore`.
//
// Every score gets a worker of its own and the worker is thrown away
// afterwards: this 2023 build crashes on the load that follows freeing a score,
// so nothing is ever freed - the whole worker goes instead.

import { inputFormat, unpackMscz, type BaseScore } from '../core/mscz';
import { findStaves, type Box, type MeasureSpot } from '../core/paint';

interface EngineScore {
  npages(): Promise<number>;
  saveMsc(format: 'mscz' | 'mscx'): Promise<Uint8Array>;
  savePdf(): Promise<Uint8Array>;
  saveSvg(page: number, drawPageBackground: boolean): Promise<string>;
  measurePositions(): Promise<{ elements: { id: number; page: number; x: number; y: number; sx: number; sy: number }[] }>;
  destroy(soft: boolean): void;
}
interface EngineApi {
  ready: Promise<void>;
  load(format: string, data: Uint8Array, fonts: Uint8Array[], doLayout: boolean): Promise<EngineScore>;
}

/** Where a measure is on its page: the whole system's height when the score has several lines. */
export type MeasureBox = MeasureSpot;

export interface Rendering {
  pdf: Uint8Array;
  /** one SVG document per page */
  pages: string[];
  /** page size in the units the measure boxes use */
  pageWidth: number;
  pageHeight: number;
  measures: MeasureBox[];
  /** every staff on every page; parts stored before bars could be painted have none */
  staves?: Box[];
}

function api(): EngineApi {
  const engine = (globalThis as { WebMscore?: EngineApi }).WebMscore;
  if (!engine) throw new Error('The notation engine did not load. Check the connection and reload the app.');
  return engine;
}

async function open(format: string, data: Uint8Array): Promise<EngineScore> {
  const engine = api();
  await engine.ready;
  // load() hands the buffer over to the worker, so it gets a copy.
  return engine.load(format, data.slice(), [], true);
}

/** Read a MusicXML file into MuseScore's own format. */
export async function importMusicXml(bytes: Uint8Array): Promise<BaseScore> {
  let score: EngineScore;
  try {
    score = await open(inputFormat(bytes), bytes);
  } catch (cause) {
    throw new Error('This file could not be read as MusicXML.', { cause });
  }
  try {
    if ((await score.npages()) < 1) throw new Error('The score in this file is empty.');
    return unpackMscz(await score.saveMsc('mscz'));
  } finally {
    score.destroy(false);
  }
}

/** Lay out a finished part and print it. */
export async function renderPart(mscz: Uint8Array): Promise<Rendering> {
  const score = await open('mscz', mscz);
  try {
    const count = await score.npages();
    if (count < 1) throw new Error('The engine laid out no pages for this part.');
    const pdf = await score.savePdf();
    const pages: string[] = [];
    for (let page = 0; page < count; page++) pages.push(await score.saveSvg(page, true));
    const positions = await score.measurePositions();
    const box = /viewBox="0 0 ([\d.]+) ([\d.]+)"/.exec(pages[0]);
    return {
      pdf,
      pages,
      pageWidth: box ? Number(box[1]) : 3060,
      pageHeight: box ? Number(box[2]) : 3960,
      measures: positions.elements.map((e) => ({
        measure: e.id + 1, page: e.page, x: e.x, y: e.y, width: e.sx, height: e.sy,
      })),
      staves: findStaves(pages),
    };
  } finally {
    score.destroy(false);
  }
}
