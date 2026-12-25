import { useState } from 'preact/hooks';
import { INSTRUMENTS, type Key } from '../core/music';
import type { PartPlan, Song } from '../core/song';
import type { StoredPart } from '../store/db';
import { MSCZ, PDF, saveFiles, shareOrDownload, zipByKey, type OutFile } from './files';

interface Row {
  key: Key;
  plan: PartPlan;
  part: StoredPart | undefined;
  /** false while this part is being made again after a change */
  current: boolean;
}

const pdfOf = (row: Row): OutFile => ({ name: `${row.plan.fileName}.pdf`, type: PDF, bytes: row.part!.pdf });
const msczOf = (row: Row): OutFile => ({ name: `${row.plan.fileName}.mscz`, type: MSCZ, bytes: row.part!.mscz });

export function ExportSheet({ song, active, parts, onClose }: {
  song: Song; active: Key; parts: Row[]; onClose: () => void;
}) {
  const [note, setNote] = useState('');
  const ready = parts.filter((row) => row.part && row.current);
  const here = ready.find((row) => row.key === active);
  const all = ready.length === parts.length;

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
          <span>{INSTRUMENTS[active].label} PDF</span>
          <button class="primary" disabled={!here} aria-label={`Share the ${INSTRUMENTS[active].label} PDF`} onClick={() => share([pdfOf(here!)])}>
            Share
          </button>
          <button disabled={!here} aria-label={`Download the ${INSTRUMENTS[active].label} PDF`} onClick={() => save([pdfOf(here!)])}>
            Download
          </button>
        </div>
        {parts.length > 1 && (
          <div class="pair">
            <span>All {parts.length} PDFs</span>
            <button disabled={!all} aria-label={`Share all ${parts.length} PDFs`} onClick={() => share(ready.map(pdfOf))}>Share</button>
            <button disabled={!all} aria-label={`Download all ${parts.length} PDFs`} onClick={() => save(ready.map(pdfOf))}>Download</button>
          </div>
        )}
        <button disabled={!here} onClick={() => save([msczOf(here!)])}>Save the {active} part as a MuseScore file</button>
        <button
          disabled={!all}
          onClick={() => save([zipByKey(ready.map((row) => ({ key: row.key, files: [pdfOf(row), msczOf(row)] })), `${song.name}.zip`)])}
        >
          Save everything as one zip, a folder per key
        </button>
        {note && <p class="status" role="status">{note}</p>}
        <div class="row end">
          <button onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}
