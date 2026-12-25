import { useEffect, useRef, useState } from 'preact/hooks';
import { INSTRUMENTS } from '../core/music';
import { newSong, type Song } from '../core/song';
import { importMusicXml } from '../engine/engine';
import { deleteSong, listSongs, saveSong } from '../store/db';

const CONVERTER = 'https://musescore.com/upload?format=PDF';

export function Library() {
  const [songs, setSongs] = useState<Song[] | null>(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const picker = useRef<HTMLInputElement>(null);

  const refresh = () => listSongs().then(setSongs, (e) => setError(String(e.message ?? e)));
  useEffect(() => void refresh(), []);

  async function importFile(file: File) {
    setError('');
    if (/\.(mscz|mscx)$/i.test(file.name)) {
      setError('MuseScore files (.mscz) cannot be read here. Download or export the score as MusicXML (.mxl) instead.');
      return;
    }
    setBusy(`Reading ${file.name}…`);
    try {
      const base = await importMusicXml(new Uint8Array(await file.arrayBuffer()));
      const song = newSong(base, file.name, crypto.randomUUID(), Date.now());
      await saveSong(song);
      location.hash = `#/song/${song.id}?new`;
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy('');
    }
  }

  async function remove(song: Song) {
    if (!confirm(`Delete "${song.name}" from this device?`)) return;
    await deleteSong(song.id);
    refresh();
  }

  return (
    <div class="screen">
      <header class="bar">
        <h1>Choro Parts</h1>
      </header>
      <main class="library">
        <section class="intro">
          <button class="primary" disabled={Boolean(busy)} onClick={() => picker.current?.click()}>
            {busy || 'Import MusicXML'}
          </button>
          <input
            ref={picker}
            type="file"
            accept=".mxl,.musicxml,.xml,application/vnd.recordare.musicxml,application/vnd.recordare.musicxml+xml,application/xml,text/xml"
            hidden
            onChange={(e) => {
              const input = e.currentTarget;
              const file = input.files?.[0];
              input.value = '';
              if (file) importFile(file);
            }}
          />
          <p class="hint">
            Have a PDF? <a href={CONVERTER} target="_blank" rel="noreferrer">Convert it on musescore.com</a>, download
            the result as MusicXML, then import that file here.
          </p>
          {error && <p class="error" role="alert">{error}</p>}
        </section>

        {songs && songs.length === 0 && <p class="empty">No songs yet. Imported songs are kept on this device.</p>}
        <ul class="songs">
          {(songs ?? []).map((song) => (
            <li key={song.id}>
              <a href={`#/song/${song.id}`}>
                <span class="song-name">{song.name}</span>
                <span class="song-meta">
                  written for {INSTRUMENTS[song.sourceKey].label} · {song.measures} measures ·{' '}
                  {new Date(song.updatedAt).toLocaleDateString()}
                </span>
              </a>
              <button class="quiet" aria-label={`Delete ${song.name}`} onClick={() => remove(song)}>Delete</button>
            </li>
          ))}
        </ul>
      </main>
    </div>
  );
}
