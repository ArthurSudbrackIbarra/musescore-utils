// A .mscz is a zip around the score (.mscx) and its style (.mss).

import { strFromU8, strToU8, unzipSync, zipSync } from 'fflate';

export interface BaseScore {
  /** the score's XML */
  mscx: string;
  /** the style file's XML */
  mss: string;
}

const CONTAINER =
  '<?xml version="1.0" encoding="UTF-8"?>\n<container>\n  <rootfiles>\n' +
  '    <rootfile full-path="score_style.mss"/>\n    <rootfile full-path="score.mscx"/>\n' +
  '  </rootfiles>\n</container>\n';

export function unpackMscz(bytes: Uint8Array): BaseScore {
  const files = unzipSync(bytes);
  const names = Object.keys(files);
  const mscxName = names
    .filter((n) => n.toLowerCase().endsWith('.mscx'))
    .sort((a, b) => a.split('/').length - b.split('/').length || a.length - b.length)[0];
  const mssName = names.find((n) => n.toLowerCase().endsWith('.mss'));
  if (!mscxName || !mssName) throw new Error('The engine returned a score without its .mscx or .mss file.');
  return { mscx: strFromU8(files[mscxName]), mss: strFromU8(files[mssName]) };
}

export function packMscz(score: BaseScore): Uint8Array {
  return zipSync({
    'score_style.mss': strToU8(score.mss),
    'score.mscx': strToU8(score.mscx),
    'META-INF/container.xml': strToU8(CONTAINER),
  });
}

/** MusicXML comes compressed (.mxl, a zip) or plain (.musicxml / .xml). */
export function inputFormat(bytes: Uint8Array): 'mxl' | 'musicxml' {
  return bytes[0] === 0x50 && bytes[1] === 0x4b ? 'mxl' : 'musicxml';
}
