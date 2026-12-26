// End-to-end check with the real engine: MusicXML in, three finished parts out.
// It reads scores from tests/local/ (not committed - they are someone's music)
// and writes PDFs and page images to tests/local/out/.  Skipped when empty.
// The C part is also written painted: by section, one bar by hand and, where
// the score has several lines, the second of them highlighted.

import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { inputFormat, unpackMscz } from '../src/core/mscz';
import { KEYS } from '../src/core/music';
import { DEFAULT_LANE_COLOR, PAINT_COLORS, findStaves, laneCount, paintRects, type Layout } from '../src/core/paint';
import { paintPdf } from '../src/core/pdf';
import { buildPartFile, newSong, planPart, withCollective } from '../src/core/song';

const here = dirname(fileURLToPath(import.meta.url));
const local = join(here, 'local');
const inputs = existsSync(local) ? readdirSync(local).filter((f) => /\.(mxl|musicxml|xml)$/i.test(f)) : [];

async function engine() {
  // The 2023 engine build predates Node having `navigator` and `fetch`.
  Object.defineProperty(globalThis, 'navigator', { value: undefined, configurable: true, writable: true });
  delete (globalThis as { fetch?: unknown }).fetch;
  const WebMscore = createRequire(import.meta.url)('webmscore');
  await WebMscore.ready;
  return WebMscore;
}

describe.skipIf(inputs.length === 0)('renders local scores with the real engine', () => {
  it('makes the three parts of every score in tests/local', async () => {
    const WebMscore = await engine();
    const out = join(local, 'out');
    mkdirSync(out, { recursive: true });
    for (const file of inputs) {
      const bytes = new Uint8Array(readFileSync(join(local, file)));
      const imported = await WebMscore.load(inputFormat(bytes), bytes, [], true);
      const base = unpackMscz(await imported.saveMsc('mscz'));
      let song = newSong(base, file, 'test', 0);
      song = withCollective({ ...song, marks: song.marks.length ? song.marks : [{ measure: 1, letter: 'A' }, { measure: 17, letter: 'B' }] }, true);
      console.log(file, '->', song.name, '| key', song.fifths, '| measures', song.measures, '| marks', JSON.stringify(song.marks));
      for (const key of KEYS) {
        const plan = planPart(song, key);
        const part = await WebMscore.load('mscz', buildPartFile(song, key), [], true);
        const pages = await part.npages();
        expect(pages).toBeGreaterThan(0);
        const stem = join(out, `${file.replace(/\.[^.]+$/, '')} ${key}`);
        writeFileSync(`${stem}.mscz`, buildPartFile(song, key));
        const pdf: Uint8Array = await part.savePdf();
        writeFileSync(`${stem}.pdf`, pdf);
        writeFileSync(`${stem}.png`, await part.savePng(0, true, false));
        writeFileSync(`${stem}.svg`, await part.saveSvg(0, true));
        if (key === 'C') {
          const positions = await part.measurePositions();
          writeFileSync(`${stem}.positions.json`, JSON.stringify(positions).slice(0, 4000));
          const drawings: string[] = [];
          for (let page = 0; page < pages; page++) drawings.push(await part.saveSvg(page, true));
          const layout: Layout = {
            measures: positions.elements.map((e: { id: number; page: number; x: number; y: number; sx: number; sy: number }) => ({
              measure: e.id + 1, page: e.page, x: e.x, y: e.y, width: e.sx, height: e.sy,
            })),
            staves: findStaves(drawings),
          };
          // every system has its staves found
          expect(layout.staves.length % laneCount(layout)).toBe(0);
          const lanes = laneCount(layout) > 1 ? { C: { staff: 1, color: DEFAULT_LANE_COLOR } } : {};
          const rects = paintRects(layout, { sections: true, bars: { 3: PAINT_COLORS[7].hex }, lanes }, song.marks, 'C');
          expect(rects.length).toBeGreaterThan(0);
          const painted = await paintPdf(pdf, rects, 3060);
          expect(new TextDecoder('latin1').decode(painted.slice(0, 5))).toBe('%PDF-');
          writeFileSync(`${stem} painted.pdf`, painted);
        }
        console.log(`  ${key}: ${plan.texts.title} | ${plan.tom} | ${pages} page(s) | ${plan.fileName}`);
      }
    }
  }, 300_000);
});
