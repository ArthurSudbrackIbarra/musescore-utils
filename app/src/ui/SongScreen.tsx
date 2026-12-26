import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { IN_C, INSTRUMENTS, PARTS, semitonesBetween, type PartId } from '../core/music';
import { buildPartFile, partFingerprint, planPart, playChordsOf, playSpeedOf, staffSpaceOf, upgradeSong, type Song } from '../core/song';
import { laneCount, paintRects, paintStrength, type Paint, type PaintRect } from '../core/paint';
import { MARK_COLORS, MARK_LETTERS, staffNames } from '../core/transform';
import { renderPart } from '../engine/engine';
import { getPart, getSong, savePart, saveSong, type StoredPart } from '../store/db';
import { ExportSheet } from './ExportSheet';
import { PaintBar, Swatches } from './PaintBar';
import { usualPaintStrength } from './prefs';
import { PlayerBar } from './PlayerBar';
import { SettingsSheet } from './SettingsSheet';
import { StaffSpaceBar } from './StaffSpaceBar';

type Parts = Partial<Record<PartId, StoredPart>>;

export function SongScreen({ id, fresh }: { id: string; fresh: boolean }) {
  const [song, setSong] = useState<Song | null | undefined>(undefined);
  const [active, setActive] = useState<PartId>('C');
  const [parts, setParts] = useState<Parts>({});
  const [working, setWorking] = useState<PartId | null>(null);
  const [error, setError] = useState('');
  // A song that was just imported waits for its settings before anything is
  // rendered: which instrument it was written for decides every transposition.
  const [confirmed, setConfirmed] = useState(!fresh);
  const [sheet, setSheet] = useState<'settings' | 'export' | null>(fresh ? 'settings' : null);
  const [picked, setPicked] = useState<number | null>(null);
  const [zoom, setZoom] = useState(1);
  const [tool, setTool] = useState<'size' | 'paint' | 'play' | null>(null);
  // the measure tapped while the player is open: it plays from there
  const [jump, setJump] = useState<{ measure: number; stamp: number } | null>(null);
  // the player's speed under the finger, while its slider is being moved
  const [speedPreview, setSpeedPreview] = useState<number | null>(null);
  // the paint strength under the finger, while its slider is being moved
  const [strengthPreview, setStrengthPreview] = useState<number | null>(null);
  const viewer = useRef<HTMLElement>(null);
  const run = useRef(0);
  const latest = useRef<Parts>({});
  latest.current = parts;

  useEffect(() => {
    getSong(id).then((found) => {
      setSong(found ? upgradeSong(found) : null);
      if (found && !found.targets.includes('C')) setActive(found.targets[0]);
    });
  }, [id]);

  // Bring every wanted part up to date, the one on screen first.
  useEffect(() => {
    if (!song || !confirmed) return;
    const mine = ++run.current;
    const order = [active, ...song.targets].filter((k, i, all) => song.targets.includes(k) && all.indexOf(k) === i);
    setError('');
    (async () => {
      for (const key of order) {
        const fingerprint = partFingerprint(song, key);
        let part = latest.current[key]?.fingerprint === fingerprint ? latest.current[key] : await getPart(song.id, key);
        if (part?.fingerprint !== fingerprint) {
          if (run.current !== mine) return;
          setWorking(key);
          const mscz = buildPartFile(song, key);
          part = { ...(await renderPart(mscz)), id: `${song.id}:${key}`, songId: song.id, key, fingerprint, mscz };
          await savePart(part);
        }
        if (run.current !== mine) return;
        const ready = part;
        setParts((now) => ({ ...now, [key]: ready }));
      }
      setWorking(null);
    })().catch((e: Error) => {
      if (run.current !== mine) return;
      setWorking(null);
      setError(e.message || String(e));
    });
  }, [song, confirmed]);

  if (song === undefined) return <div class="screen"><p class="empty">Opening…</p></div>;
  if (song === null) {
    return (
      <div class="screen">
        <p class="empty">This song is not on this device. <a href="#/">Back to the library</a></p>
      </div>
    );
  }

  const update = (next: Song) => {
    const stamped = { ...next, updatedAt: Date.now() };
    setSong(stamped);
    saveSong(stamped).catch((e: Error) => setError(e.message));
  };

  const part = parts[active];
  const current = part && part.fingerprint === partFingerprint(song, active);
  const markHere = picked === null ? undefined : song.marks.find((m) => m.measure === picked);

  const paint: Paint = song.paint ?? {};
  const strength = paintStrength(paint, usualPaintStrength());
  const rectsFor = (key: PartId): PaintRect[] => {
    const made = parts[key];
    return made ? paintRects({ measures: made.measures, staves: made.staves ?? [] }, song.paint, song.marks, key) : [];
  };
  // The lines of the score, by name; a lead sheet has one and offers no choice.
  const lanesOf = (made: StoredPart): string[] => {
    const names = staffNames(song.base.mscx);
    return Array.from({ length: laneCount({ measures: made.measures, staves: made.staves ?? [] }) }, (_unused, i) => names[i] ?? '');
  };
  const paintHere = picked === null ? undefined : paint.bars?.[picked];
  const setBar = (color: string | null) => {
    if (picked === null) return;
    const bars = { ...paint.bars };
    if (color) bars[picked] = color;
    else delete bars[picked];
    update({ ...song, paint: { ...paint, bars } });
    setPicked(null);
  };

  const setMark = (letter: string | null) => {
    if (picked === null) return;
    const others = song.marks.filter((m) => m.measure !== picked);
    update({ ...song, marks: letter ? [...others, { measure: picked, letter }].sort((a, b) => a.measure - b.measure) : others });
    setPicked(null);
  };

  return (
    <div class="screen">
      <header class="bar">
        <a class="back" href="#/" aria-label="Back to the library">
          <svg width="10" height="18" viewBox="0 0 10 18" fill="none" stroke="currentColor" stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M8.5 1.5 1.5 9l7 7.5" />
          </svg>
        </a>
        <h1>{song.name}</h1>
        <button onClick={() => setSheet('settings')}>Settings</button>
        <button class="primary" onClick={() => setSheet('export')}>Export</button>
      </header>

      <nav class="tabs" role="tablist">
        {song.targets.map((key) => (
          <button
            key={key}
            role="tab"
            aria-selected={key === active}
            class={key === active ? 'tab on' : 'tab'}
            onClick={() => { setActive(key); setPicked(null); }}
          >
            <span class="tab-name"><b>{key}</b>{PARTS[key].detail && <span>{PARTS[key].detail}</span>}</span>
            {working === key && <span class="dot" aria-label="rendering" />}
          </button>
        ))}
      </nav>

      {error && <p class="error" role="alert">Could not make this part: {error}</p>}

      <main class="viewer" ref={viewer}>
        {part ? (
          <>
            {!current && <p class="status">Updating…</p>}
            <Pages part={part} zoom={zoom} picked={picked} paint={current ? rectsFor(active) : []} strength={strengthPreview ?? strength} onPick={(measure) => {
              if (tool === 'play') setJump({ measure, stamp: Date.now() });
              else { setTool(null); setPicked(measure); }
            }} />
            {tool === null && picked === null && (
              <span class="tools">
                <button onClick={() => setTool('size')}>Staff space</button>
                <button onClick={() => setTool('paint')}>Paint</button>
                {part.playback && (
                  <button class="icon" aria-label="Play" onClick={() => { setJump(null); setTool('play'); }}>
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M3.5 2.3v11.4a.7.7 0 0 0 1.1.6l8.7-5.7a.7.7 0 0 0 0-1.2L4.6 1.7a.7.7 0 0 0-1.1.6Z" /></svg>
                  </button>
                )}
              </span>
            )}
            <span class="zoom">
              <button aria-label="Zoom out" disabled={zoom <= 1} onClick={() => setZoom((z) => Math.max(1, z - 0.5))}>−</button>
              <button aria-label="Zoom in" disabled={zoom >= 3} onClick={() => setZoom((z) => Math.min(3, z + 0.5))}>+</button>
            </span>
            {tool !== 'size' && (
              <p class="hint center">{tool === 'play' ? 'Tap a measure to play from there.' : 'Tap a measure to mark, paint or play from it.'}</p>
            )}
          </>
        ) : (
          <p class="empty">{confirmed ? (error ? '' : `Making the ${PARTS[active].label} part…`) : 'Check the settings to make the parts.'}</p>
        )}
      </main>

      {picked !== null && (
        <div class="sheet marks" role="dialog" aria-label={`Measure ${picked}`}>
          <div class="spread">
            <p><b>Measure {picked}</b></p>
            {current && part?.playback && (
              <button class="from-here" onClick={() => { setJump({ measure: picked, stamp: Date.now() }); setPicked(null); setTool('play'); }}>
                <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M3.5 2.3v11.4a.7.7 0 0 0 1.1.6l8.7-5.7a.7.7 0 0 0 0-1.2L4.6 1.7a.7.7 0 0 0-1.1.6Z" /></svg>
                Play from here
              </button>
            )}
          </div>
          <p>A section starts here</p>
          <div class="letters">
            {MARK_LETTERS.map((letter) => (
              <button
                key={letter}
                class={markHere?.letter === letter ? 'letter on' : 'letter'}
                style={{ '--mark': MARK_COLORS[letter] }}
                onClick={() => setMark(letter)}
              >
                {letter}
              </button>
            ))}
          </div>
          <p>Or paint this bar</p>
          <Swatches label="Colour of this bar" chosen={paintHere} onPick={setBar} />
          <div class="row end">
            {paintHere && <button onClick={() => setBar(null)}>Remove paint</button>}
            {markHere && <button onClick={() => setMark(null)}>Remove mark</button>}
            <button onClick={() => setPicked(null)}>Cancel</button>
          </div>
        </div>
      )}

      {tool === 'paint' && (
        <PaintBar
          paint={paint}
          part={active}
          lanes={part ? lanesOf(part) : []}
          sections={song.marks.length > 0}
          strength={strength}
          onPreview={setStrengthPreview}
          onChange={(next) => update({ ...song, paint: next })}
          onClose={() => { setStrengthPreview(null); setTool(null); }}
        />
      )}

      {tool === 'play' && part?.playback && (
        <PlayerBar
          key={`${part.id}:${part.fingerprint}`}
          playback={part.playback}
          // An instrument's part is heard as that instrument sounds it, so the
          // three of them sound the same and can be played along with.
          transpose={active === IN_C ? 0 : semitonesBetween(active, 'C')}
          note={active === IN_C || active === 'C' ? '' : `Heard as a ${INSTRUMENTS[active].key} instrument sounds it.`}
          pageWidth={part.pageWidth}
          pageHeight={part.pageHeight}
          staff={part.staves?.[0]?.height ?? part.measures[0]?.height ?? 0}
          stage={() => viewer.current}
          jump={jump}
          onJumped={() => setJump(null)}
          // Speed and chords are the song's, not the part's: they stay as set
          // from one part to the next and the next time the song is opened.
          speed={speedPreview ?? playSpeedOf(song)}
          chords={playChordsOf(song)}
          onSpeed={(value, settled) => {
            setSpeedPreview(settled ? null : value);
            if (settled && value !== playSpeedOf(song)) update({ ...song, player: { ...song.player, speed: value } });
          }}
          onChords={(on) => update({ ...song, player: { ...song.player, chords: on } })}
          onClose={() => { setSpeedPreview(null); setTool(null); }}
        />
      )}

      {tool === 'size' && (
        <StaffSpaceBar
          value={staffSpaceOf(song)}
          pages={current ? part!.pages.length : null}
          onChange={(staffSpace) => update({ ...song, staffSpace })}
          onClose={() => setTool(null)}
        />
      )}

      {sheet === 'settings' && (
        <SettingsSheet
          song={song}
          fresh={!confirmed}
          onCancel={() => {
            if (!confirmed) location.hash = '#/';
            setSheet(null);
          }}
          onSave={(next) => {
            update(next);
            if (!next.targets.includes(active)) setActive(next.targets[0]);
            if (!confirmed) history.replaceState(null, '', `#/song/${song.id}`);
            setConfirmed(true);
            setSheet(null);
          }}
        />
      )}
      {sheet === 'export' && (
        <ExportSheet
          song={song}
          active={active}
          parts={song.targets.map((key) => ({ key, plan: planPart(song, key), part: parts[key], current: parts[key]?.fingerprint === partFingerprint(song, key), paint: rectsFor(key), strength }))}
          onClose={() => setSheet(null)}
        />
      )}
    </div>
  );
}

function Pages({ part, zoom, picked, paint, strength, onPick }: {
  part: StoredPart; zoom: number; picked: number | null; paint: PaintRect[]; strength: number; onPick: (measure: number) => void;
}) {
  const urls = useMemo(
    () => part.pages.map((svg) => URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }))),
    [part],
  );
  useEffect(() => () => urls.forEach((url) => URL.revokeObjectURL(url)), [urls]);
  // The height of one staff: a bar's own box covers every line of the score.
  const staff = part.staves?.[0]?.height;
  const percent = (value: number, of: number) => `${(100 * value) / of}%`;

  return (
    <div class="scroller">
      <div class="pages" style={{ width: `${zoom * 100}%`, maxWidth: `${zoom * 900}px` }}>
        {urls.map((url, page) => (
          <div key={url} class="page" style={{ aspectRatio: `${part.pageWidth} / ${part.pageHeight}` }}>
            <img src={url} alt={`Page ${page + 1}`} draggable={false} />
            {paint.filter((r) => r.page === page).map((r, i) => (
              <span
                key={i}
                class="paint"
                style={{
                  left: percent(r.x, part.pageWidth),
                  top: percent(r.y, part.pageHeight),
                  width: percent(r.width, part.pageWidth),
                  height: percent(r.height, part.pageHeight),
                  // a radius in percent is taken of each side on its own, so both are given
                  borderRadius: `${percent(r.radius, r.width)} / ${percent(r.radius, r.height)}`,
                  background: r.color,
                  opacity: strength,
                }}
              />
            ))}
            {part.measures.filter((m) => m.page === page).map((m) => (
              <button
                key={m.measure}
                class={picked === m.measure ? 'measure picked' : 'measure'}
                aria-label={`Measure ${m.measure}`}
                // The box the engine reports is the staves alone; reach a little
                // above and below so a finger finds it.
                style={{
                  left: percent(m.x, part.pageWidth),
                  top: percent(m.y - (staff ?? m.height) * 0.6, part.pageHeight),
                  width: percent(m.width, part.pageWidth),
                  height: percent(m.height + (staff ?? m.height) * 1.2, part.pageHeight),
                }}
                onClick={() => onPick(m.measure)}
              />
            ))}
            <span class="playhead" hidden />
          </div>
        ))}
      </div>
    </div>
  );
}
