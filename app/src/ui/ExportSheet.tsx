import { useEffect, useState } from 'preact/hooks';
import { PARTS, type PartId } from '../core/music';
import type { PaintRect } from '../core/paint';
import { paintPdf } from '../core/pdf';
import type { PartPlan, Song } from '../core/song';
import type { StoredPart } from '../store/db';
import { MSCZ, PDF, saveFiles, shareOrDownload, zipByKey, type OutFile } from './files';

interface Row {
  key: PartId;
  plan: PartPlan;
  part: StoredPart | undefined;
  /** false while this part is being made again after a change */
  current: boolean;
  /** the painted bars of this part, to be drawn into its PDF */
  paint: PaintRect[];
  /** how much of the paint's colour shows, 0 to 1 */
  strength: number;
}

const msczOf = (row: Row): OutFile => ({ name: `${row.plan.fileName}.mscz`, type: MSCZ, bytes: row.part!.mscz });

export function ExportSheet({ song, active, parts, onClose }: {
  song: Song; active: PartId; parts: Row[]; onClose: () => void;
}) {
  const [note, setNote] = useState('');
  const ready = parts.filter((row) => row.part && row.current);
  const here = ready.find((row) => row.key === active);
  const all = ready.length === parts.length;

  // The PDFs with the paint on them are made as the sheet opens, not on a tap:
  // sharing has to follow the tap at once or the browser refuses it.
  const [pdfs, setPdfs] = useState<Partial<Record<PartId, Uint8Array>>>({});
  const stamp = ready.map((row) => row.part!.fingerprint + row.strength + JSON.stringify(row.paint)).join('|');
  useEffect(() => {
    let stale = false;
    setPdfs({});
    Promise.all(ready.map(async (row) => [row.key, await paintPdf(row.part!.pdf, row.paint, row.part!.pageWidth, row.strength)] as const))
      .then((made) => { if (!stale) setPdfs(Object.fromEntries(made)); })
      .catch((e: Error) => { if (!stale) setNote(`The PDFs could not be made: ${e.message || e}`); });
    return () => { stale = true; };
  }, [stamp]);
  const pdfOf = (row: Row): OutFile => ({ name: `${row.plan.fileName}.pdf`, type: PDF, bytes: pdfs[row.key]! });
  const hereReady = !!here && !!pdfs[here.key];
  const allReady = all && ready.every((row) => pdfs[row.key]);

  const share = async (files: OutFile[]) => {
    const how = await shareOrDownload(files, song.name);
    if (how === 'downloaded') setNote(files.length > 1 ? `${files.length} files saved to Downloads.` : `${files[0].name} saved to Downloads.`);
    if (how === 'shared') onClose();
  };
  const save = async (files: OutFile[]) => {
    await saveFiles(files);
    setNote(files.length > 1 ? `${files.length} files saved to Downloads.` : `${files[0].name} saved to Downloads.`);
  };

  return (
    <div class="backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div class="sheet export" role="dialog" aria-label="Export">
        <h2>Export</h2>
        {!all && <p class="hint">Some parts are still being made; they can be exported when they are done.</p>}
        <div class="pair">
          <span>{PARTS[active].label} PDF</span>
          <button class="primary" disabled={!hereReady} aria-label={`Share the ${PARTS[active].label} PDF`} onClick={() => share([pdfOf(here!)])}>
            Share
          </button>
          <button disabled={!hereReady} aria-label={`Download the ${PARTS[active].label} PDF`} onClick={() => save([pdfOf(here!)])}>
            Download
          </button>
        </div>
        {parts.length > 1 && (
          <div class="pair">
            <span>All {parts.length} PDFs</span>
            <button disabled={!allReady} aria-label={`Share all ${parts.length} PDFs`} onClick={() => share(ready.map(pdfOf))}>Share</button>
            <button disabled={!allReady} aria-label={`Download all ${parts.length} PDFs`} onClick={() => save(ready.map(pdfOf))}>Download</button>
          </div>
        )}
        <button disabled={!here} onClick={() => save([msczOf(here!)])}>Save the {active} part as a MuseScore file</button>
        <button
          disabled={!allReady}
          onClick={() => save([zipByKey(ready.map((row) => ({ key: row.key, files: [pdfOf(row), msczOf(row)] })), `${song.name}.zip`)])}
        >
          Save all as one zip, a folder per key
        </button>
        {note && <p class="status" role="status">{note}</p>}
        <div class="row end">
          <button onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}
