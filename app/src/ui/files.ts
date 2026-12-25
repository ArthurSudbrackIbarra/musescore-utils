// Getting files out of the app: the share sheet where there is one, a plain
// download everywhere else.

import { zipSync } from 'fflate';
import { INSTRUMENTS, type Key } from '../core/music';

export interface OutFile {
  name: string;
  type: string;
  bytes: Uint8Array;
}

export const PDF = 'application/pdf';
export const MSCZ = 'application/octet-stream';

function download(file: OutFile): void {
  const url = URL.createObjectURL(new Blob([file.bytes as BlobPart], { type: file.type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = file.name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Share through the system sheet when it takes files; otherwise download. */
export async function shareOrDownload(files: OutFile[], title: string): Promise<'shared' | 'downloaded' | 'cancelled'> {
  const shareable = files.map((f) => new File([f.bytes as BlobPart], f.name, { type: f.type }));
  if (navigator.canShare?.({ files: shareable })) {
    try {
      await navigator.share({ files: shareable, title });
      return 'shared';
    } catch (error) {
      if ((error as DOMException).name === 'AbortError') return 'cancelled';
      // fall through: some share targets refuse a file type they claimed to take
    }
  }
  files.forEach(download);
  return 'downloaded';
}

export function saveFiles(files: OutFile[]): void {
  files.forEach(download);
}

/** One zip with a folder per key, the way the library on disk is laid out. */
export function zipByKey(parts: { key: Key; files: OutFile[] }[], name: string): OutFile {
  const tree: Record<string, Uint8Array> = {};
  for (const part of parts) {
    for (const file of part.files) tree[`${INSTRUMENTS[part.key].folder}/${file.name}`] = file.bytes;
  }
  return { name, type: 'application/zip', bytes: zipSync(tree) };
}
