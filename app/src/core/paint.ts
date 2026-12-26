// Pastel backgrounds behind bars: a whole section in its colour, single bars in
// a colour of their own, and whole lines of a score with several lines.
//
// MuseScore has no such thing as a bar background, so none of this goes into
// the score.  It is worked out from where the engine put the bars and the
// staves, and drawn over the page: in the score view and in the exported PDFs.

import type { PartId } from './music';
import { MARK_COLORS, MARK_FALLBACK, type SectionMark } from './transform';

/** How much of the colour shows unless the user chose otherwise: 7 %, the rest is the paper. */
export const PAINT_STRENGTH = 0.07;
export const MIN_PAINT_STRENGTH = 0.02;
export const MAX_PAINT_STRENGTH = 0.5;

export const PAINT_COLORS: { name: string; hex: string }[] = [
  { name: 'Yellow', hex: '#e6b400' },
  { name: 'Orange', hex: '#e07800' },
  { name: 'Red', hex: '#d92b2b' },
  { name: 'Pink', hex: '#d400aa' },
  { name: 'Purple', hex: '#6a3cc8' },
  { name: 'Blue', hex: '#0055ff' },
  { name: 'Teal', hex: '#00a0aa' },
  { name: 'Green', hex: '#00963c' },
];

/** Colours of painted lines, by 0-based line of the system from the top. */
export type Lanes = Record<number, string>;

export interface Paint {
  /** every bar takes the colour of the section it is in */
  sections?: boolean;
  /** bars painted one by one, by 1-based measure; these win over the section */
  bars?: Record<number, string>;
  /** the painted lines, chosen for each part */
  lanes?: Partial<Record<PartId, Lanes>>;
  /** how much of the colour shows, 0 to 1; unset until the user chooses */
  strength?: number;
}

/**
 * How much of the colour shows for this paint: what the song has, else `usual`
 * (what the user chose last, anywhere), else the default.  Always within the
 * limits and a whole number of percent.
 */
export function paintStrength(paint: Paint | undefined, usual?: number): number {
  const wanted = paint?.strength ?? usual ?? PAINT_STRENGTH;
  if (!Number.isFinite(wanted)) return PAINT_STRENGTH;
  return Math.round(Math.min(MAX_PAINT_STRENGTH, Math.max(MIN_PAINT_STRENGTH, wanted)) * 100) / 100;
}

/** A rectangle on a page, in the units of the page drawing. */
export interface Box {
  page: number;
  x: number;
  y: number;
  width: number;
  height: number;
}
export interface MeasureSpot extends Box {
  /** 1-based measure number */
  measure: number;
}
export interface PaintRect extends Box {
  color: string;
  /** corner radius */
  radius: number;
}
export interface Layout {
  measures: MeasureSpot[];
  /** every five-line staff on every page; empty when they could not be found */
  staves: Box[];
}

// How far a tint reaches past the staff, in staff heights: room above for chord
// symbols and the head of a section pin, a little less below.
const ABOVE = 1.15;
const BELOW = 0.55;
const LANE_REACH = 0.45;
const RADIUS = 0.12;
const NEAR = 0.5;

/** Find the staves in the page drawings the engine makes. */
export function findStaves(pages: string[]): Box[] {
  const staves: Box[] = [];
  pages.forEach((svg, page) => {
    // Each staff line is one polyline; a staff is five of them, evenly spaced.
    const lines = new Map<number, { x1: number; x2: number }>();
    for (const [, points] of svg.matchAll(/<polyline class="StaffLines"[^>]*points="([^"]+)"/g)) {
      const [a, b] = points.trim().split(/\s+/).map((p) => p.split(',').map(Number));
      if (!a || !b || a[1] !== b[1]) continue;
      const y = a[1];
      const seen = lines.get(y);
      const x1 = Math.min(a[0], b[0], seen?.x1 ?? Infinity);
      const x2 = Math.max(a[0], b[0], seen?.x2 ?? -Infinity);
      lines.set(y, { x1, x2 });
    }
    const ys = [...lines.keys()].sort((p, q) => p - q);
    if (ys.length % 5 !== 0) return;
    for (let i = 0; i < ys.length; i += 5) {
      const { x1, x2 } = lines.get(ys[i])!;
      staves.push({ page, x: x1, y: ys[i], width: x2 - x1, height: ys[i + 4] - ys[i] });
    }
  });
  return staves;
}

interface System extends Box {
  measures: MeasureSpot[];
  staves: Box[];
  /** how far a tint may reach above and below without meeting the next system */
  above: number;
  below: number;
}

function systemsOf(layout: Layout): System[] {
  const systems: System[] = [];
  for (const m of layout.measures) {
    let system = systems.find((s) => s.page === m.page && Math.abs(s.y - m.y) < NEAR);
    if (!system) {
      system = { page: m.page, x: m.x, y: m.y, width: 0, height: m.height, measures: [], staves: [], above: 0, below: 0 };
      systems.push(system);
    }
    system.measures.push(m);
    const right = Math.max(system.x + system.width, m.x + m.width);
    system.x = Math.min(system.x, m.x);
    system.width = right - system.x;
  }
  systems.sort((a, b) => a.page - b.page || a.y - b.y);
  systems.forEach((system, i) => {
    const inside = layout.staves
      .filter((s) => s.page === system.page && s.y >= system.y - NEAR && s.y + s.height <= system.y + system.height + NEAR)
      .sort((a, b) => a.y - b.y);
    // With no staves found, the bar's own box stands in for a single staff.
    system.staves = inside.length ? inside : [{ page: system.page, x: system.x, y: system.y, width: system.width, height: system.height }];
    const staff = system.staves[0].height;
    const before = systems[i - 1]?.page === system.page ? systems[i - 1] : undefined;
    const after = systems[i + 1]?.page === system.page ? systems[i + 1] : undefined;
    system.above = Math.min(ABOVE * staff, before ? (system.y - (before.y + before.height)) / 2 : Infinity);
    system.below = Math.min(BELOW * staff, after ? (after.y - (system.y + system.height)) / 2 : Infinity);
  });
  return systems;
}

/** How many lines the score has: 1 for a lead sheet. */
export function laneCount(layout: Layout): number {
  return Math.max(1, ...systemsOf(layout).map((s) => s.staves.length));
}

/** The colour of the section each measure belongs to. */
export function sectionColors(marks: SectionMark[], measures: number): Map<number, string> {
  const colors = new Map<number, string>();
  const sorted = [...marks].sort((a, b) => a.measure - b.measure);
  for (const [i, mark] of sorted.entries()) {
    const end = sorted[i + 1]?.measure ?? measures + 1;
    for (let m = mark.measure; m < end; m++) colors.set(m, MARK_COLORS[mark.letter] ?? MARK_FALLBACK);
  }
  return colors;
}

/** Everything to draw for one part. */
export function paintRects(layout: Layout, paint: Paint | undefined, marks: SectionMark[], key: PartId): PaintRect[] {
  if (!paint) return [];
  const last = Math.max(0, ...layout.measures.map((m) => m.measure));
  const colors = paint.sections ? sectionColors(marks, last) : new Map<number, string>();
  for (const [measure, color] of Object.entries(paint.bars ?? {})) colors.set(Number(measure), color);
  const lanes = paint.lanes?.[key] ?? {};
  if (!colors.size && !Object.keys(lanes).length) return [];

  const rects: PaintRect[] = [];
  for (const system of systemsOf(layout)) {
    const staff = system.staves[0].height;
    const radius = RADIUS * staff;
    const top = system.y - system.above;
    const bottom = system.y + system.height + system.below;

    // A painted line keeps its own colour: bar tints stop above it and start
    // again below it, since two tints on top of each other turn muddy.
    const spans: [number, number][] = [];
    let from = top;
    system.staves.forEach((line, i) => {
      const color = lanes[i];
      if (!color) return;
      const upper = system.staves[i - 1];
      const lower = system.staves[i + 1];
      const up = Math.min(LANE_REACH * staff, upper ? (line.y - (upper.y + upper.height)) / 2 : system.above);
      const down = Math.min(LANE_REACH * staff, lower ? (lower.y - (line.y + line.height)) / 2 : system.below);
      const y = line.y - up;
      const end = line.y + line.height + down;
      rects.push({ page: system.page, x: system.x, y, width: system.width, height: end - y, color, radius });
      if (y - from > NEAR) spans.push([from, y]);
      from = end;
    });
    if (bottom - from > NEAR) spans.push([from, bottom]);

    // Neighbouring bars of one colour become one stretch, so it has no seams.
    let run: { x: number; width: number; color: string } | undefined;
    const flush = () => {
      if (!run) return;
      for (const [from, to] of spans) {
        rects.push({ page: system.page, x: run.x, y: from, width: run.width, height: to - from, color: run.color, radius });
      }
      run = undefined;
    };
    for (const m of [...system.measures].sort((p, q) => p.x - q.x)) {
      const color = colors.get(m.measure);
      if (run && color === run.color && Math.abs(run.x + run.width - m.x) < NEAR) {
        run.width = m.x + m.width - run.x;
        continue;
      }
      flush();
      if (color) run = { x: m.x, width: m.width, color };
    }
    flush();
  }
  return rects;
}
