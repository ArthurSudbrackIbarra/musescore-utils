// Everything the app keeps lives on the device, in IndexedDB: the songs, and
// the last rendering of each part so a song opens instantly and offline.

import type { PartId } from '../core/music';
import type { Song } from '../core/song';
import type { Rendering } from '../engine/engine';

export interface StoredPart extends Rendering {
  /** `${songId}:${key}` */
  id: string;
  songId: string;
  key: PartId;
  fingerprint: string;
  /** the part as a MuseScore file */
  mscz: Uint8Array;
}

const NAME = 'choro-parts';
const SONGS = 'songs';
const PARTS = 'parts';

let opening: Promise<IDBDatabase> | null = null;

function database(): Promise<IDBDatabase> {
  opening ??= new Promise((resolve, reject) => {
    const request = indexedDB.open(NAME, 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore(SONGS, { keyPath: 'id' });
      request.result.createObjectStore(PARTS, { keyPath: 'id' }).createIndex('song', 'songId');
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  return opening;
}

function done<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function store(name: string, mode: IDBTransactionMode): Promise<IDBObjectStore> {
  return (await database()).transaction(name, mode).objectStore(name);
}

export async function listSongs(): Promise<Song[]> {
  const songs = await done<Song[]>((await store(SONGS, 'readonly')).getAll());
  return songs.sort((a, b) => b.updatedAt - a.updatedAt);
}

export async function getSong(id: string): Promise<Song | undefined> {
  return done<Song | undefined>((await store(SONGS, 'readonly')).get(id));
}

export async function saveSong(song: Song): Promise<void> {
  await done((await store(SONGS, 'readwrite')).put(song));
}

export async function deleteSong(id: string): Promise<void> {
  await done((await store(SONGS, 'readwrite')).delete(id));
  const parts = await store(PARTS, 'readwrite');
  for (const key of await done(parts.index('song').getAllKeys(id))) parts.delete(key);
}

export async function getPart(songId: string, key: PartId): Promise<StoredPart | undefined> {
  return done<StoredPart | undefined>((await store(PARTS, 'readonly')).get(`${songId}:${key}`));
}

export async function savePart(part: StoredPart): Promise<void> {
  await done((await store(PARTS, 'readwrite')).put(part));
}
