// Draws the painted bars into a PDF the engine made.

import type { PaintRect } from './paint';

const channels = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as [number, number, number];

/** A rectangle with rounded corners, as an SVG path starting at its top-left corner. */
export function roundedPath(width: number, height: number, radius: number): string {
  const r = Math.max(0, Math.min(radius, width / 2, height / 2));
  const n = (value: number) => Number(value.toFixed(3));
  return (
    `M ${n(r)} 0 H ${n(width - r)} A ${n(r)} ${n(r)} 0 0 1 ${n(width)} ${n(r)} V ${n(height - r)} ` +
    `A ${n(r)} ${n(r)} 0 0 1 ${n(width - r)} ${n(height)} H ${n(r)} A ${n(r)} ${n(r)} 0 0 1 0 ${n(height - r)} ` +
    `V ${n(r)} A ${n(r)} ${n(r)} 0 0 1 ${n(r)} 0 Z`
  );
}

/**
 * The same PDF with the tints on it.  They are laid over the page and
 * multiplied with it, so the paper takes the colour and the ink stays as it is.
 * `pageWidth` is the page's width in the units the rectangles use, `strength`
 * how much of the colour shows, 0 to 1.
 */
export async function paintPdf(pdf: Uint8Array, rects: PaintRect[], pageWidth: number, strength: number): Promise<Uint8Array> {
  if (!rects.length) return pdf;
  // Only an export of a painted score needs this library, so it is loaded then.
  const { PDFDocument, BlendMode, rgb } = await import('pdf-lib');
  const doc = await PDFDocument.load(pdf);
  doc.getPages().forEach((page, index) => {
    const { width, height } = page.getSize();
    const scale = width / pageWidth;
    for (const rect of rects) {
      if (rect.page !== index) continue;
      page.drawSvgPath(roundedPath(rect.width, rect.height, rect.radius), {
        x: rect.x * scale,
        y: height - rect.y * scale,
        scale,
        color: rgb(...channels(rect.color)),
        opacity: strength,
        borderWidth: 0,
        blendMode: BlendMode.Multiply,
      });
    }
  });
  return doc.save();
}
