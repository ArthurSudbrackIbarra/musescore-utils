// End-to-end check with the real engine: MusicXML in, every finished part out.
// It reads scores from tests/local/ (not committed - they are someone's music)
// and writes PDFs and page images to tests/local/out/.  Skipped when empty.
// The C part is also written painted: by section, one bar by hand and, where
// the score has several lines, the first two of them painted.

import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { inputFormat, unpackMscz } from '../src/core/mscz';
import { PART_IDS } from '../src/core/music';
import { PAINT_COLORS, findStaves, laneCount, paintRects, type Layout } from '../src/core/paint';
import { readMidi } from '../src/core/midi';
import { paintPdf } from '../src/core/pdf';
import { buildPlayback, chordChannels } from '../src/core/playback';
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
  it.each(inputs)('makes every part of %s', async (file) => {
    const WebMscore = await engine();
    const out = join(local, 'out');
    mkdirSync(out, { recursive: true });
    const bytes = new Uint8Array(readFileSync(join(local, file)));
    const imported = await WebMscore.load(inputFormat(bytes), bytes, [], true);
    const base = unpackMscz(await imported.saveMsc('mscz'));
    let song = newSong(base, file, 'test', 0);
    song = withCollective({ ...song, marks: song.marks.length ? song.marks : [{ measure: 1, letter: 'A' }, { measure: 17, letter: 'B' }] }, true);
    console.log(file, '->', song.name, '| key', song.fifths, '| measures', song.measures, '| marks', JSON.stringify(song.marks));
    for (const key of PART_IDS) {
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
        const lanes = laneCount(layout) > 1 ? { C: { 0: PAINT_COLORS[1].hex, 1: PAINT_COLORS[5].hex } } : {};
        const rects = paintRects(layout, { sections: true, bars: { 3: PAINT_COLORS[7].hex }, lanes }, song.marks, 'C');
        expect(rects.length).toBeGreaterThan(0);
        const painted = await paintPdf(pdf, rects, 3060, 0.07);
        expect(new TextDecoder('latin1').decode(painted.slice(0, 5))).toBe('%PDF-');
        writeFileSync(`${stem} painted.pdf`, painted);

        // Playback: the playhead's path meets the notes, in place and in time.
        const starts = positions.events.map((e: { elid: number; position: number }) => ({ measure: e.elid + 1, time: e.position / 1000 }));
        const midi = readMidi(await part.saveMidi(true, true));
        const playback = buildPlayback(midi, chordChannels(unpackMscz(buildPartFile(song, key)).mscx), layout.measures, starts, await part.saveXml());
        expect(playback.frames.length).toBeGreaterThan(song.measures);
        expect(playback.frames.every((f, i, all) => i === 0 || f.time >= all[i - 1].time)).toBe(true);
        const drawn = drawings.map((svg) => [...svg.matchAll(/<path class="(?:Note|Rest)"[^>]*transform="matrix\([\d.]+,0,0,[\d.]+,([\d.]+),([\d.]+)\)"/g)].map((m) => ({ x: Number(m[1]), y: Number(m[2]) })));
        const boxes = new Map(layout.measures.map((m) => [m.measure, m]));
        let worstPlace = 0;
        let placed = 0;
        for (const frame of playback.frames) {
          if (frame.x === boxes.get(frame.measure)!.x) continue; // a measure-long rest: the playhead starts at the barline
          const near = Math.min(...drawn[frame.page].filter((d) => d.y > frame.y - frame.height && d.y < frame.y + 2 * frame.height).map((d) => Math.abs(d.x - frame.x)));
          worstPlace = Math.max(worstPlace, near);
          placed++;
        }
        const melody = playback.notes.filter((n) => !n.chord);
        const worstTime = Math.max(...melody.map((n) => Math.min(...playback.frames.map((f) => Math.abs(f.time - n.time)))));
        console.log(`  playback: ${playback.notes.length} notes (${playback.notes.length - melody.length} of chords), ${playback.frames.length} frames (${placed} on a note or rest), ${playback.duration.toFixed(2)} s; furthest from a drawn note ${worstPlace.toFixed(2)} units, from a note's time ${(worstTime * 1000).toFixed(2)} ms`);
        expect(worstPlace).toBeLessThan(4);
        expect(worstTime).toBeLessThan(0.002);
      }
      console.log(`  ${key}: ${plan.texts.title} | ${plan.tom} | ${pages} page(s) | ${plan.fileName}`);
    }
  }, 300_000);
});
