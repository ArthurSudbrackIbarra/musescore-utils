// The house style: what makes a part look like the ones in the Oficina de
// Choro folders.  Values were read from a finished score's style file.

/** Staff space in inches, as MuseScore's Page settings dialog shows it. */
export const DEFAULT_STAFF_SPACE = 0.067;
export const MIN_STAFF_SPACE = 0.04;
export const MAX_STAFF_SPACE = 0.1;

const HOUSE_STYLE: Record<string, string> = {
  // The two settings the Easy Colorful Notation plugin changes.
  smallNoteMag: '2',
  stemWidth: '0.2',
  // Letter page, 15 mm margins.  The staff space is set per song.
  pageWidth: '8.5',
  pageHeight: '11',
  pagePrintableWidth: '7.3189',
  pageEvenLeftMargin: '0.590551',
  pageOddLeftMargin: '0.590551',
  pageEvenTopMargin: '0.590551',
  pageEvenBottomMargin: '0.590551',
  pageOddTopMargin: '0.590551',
  pageOddBottomMargin: '0.590551',
  // Spacing and text sizes MuseScore itself uses; a MusicXML import sets its own.
  minNoteDistance: '0.35',
  barNoteDistance: '1.25',
  clefKeyDistance: '0.75',
  accidentalDistance: '0.25',
  tupletFontSize: '9',
  measureNumberFontSize: '8',
  titleFontSize: '22',
  subTitleFontSize: '14',
  composerFontSize: '10',
  lyricistFontSize: '10',
  chordSymbolAFontSize: '10',
};

/**
 * Apply the house style to a MuseScore style file (.mss).  Everything on the
 * page is measured in staff spaces, so a smaller one fits more on a line.
 */
export function applyHouseStyle(mss: string, staffSpace = DEFAULT_STAFF_SPACE): string {
  let out = mss;
  // the style file keeps it in millimetres
  const style = { ...HOUSE_STYLE, Spatium: (staffSpace * 25.4).toFixed(4) };
  for (const [key, value] of Object.entries(style)) {
    const tag = new RegExp(`<${key}>[^<]*</${key}>`);
    if (tag.test(out)) out = out.replace(tag, `<${key}>${value}</${key}>`);
    else out = out.replace('</Style>', `  <${key}>${value}</${key}>\n  </Style>`);
  }
  return out;
}
