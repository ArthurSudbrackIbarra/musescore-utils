import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { spotAt, timeOfMeasure, type Playback } from '../core/playback';
import { MAX_PLAY_SPEED as MAX_SPEED, MIN_PLAY_SPEED as MIN_SPEED, playSpeed } from '../core/song';
import { Player, preparePiano } from './player';

const STEP = 0.05;
/** What is drawn now is seen at the screen's next refresh, about this many seconds on. */
const SCREEN = 1 / 60;

/**
 * Plays the part on screen and moves the playhead over it.  The score stays
 * in view above; tapping a measure there plays from that measure.
 */
export function PlayerBar({ playback, transpose, note, pageWidth, pageHeight, staff, stage, jump, onJumped, speed, chords, onSpeed, onChords, onClose }: {
  playback: Playback;
  /** semitones added to what is printed, so every part sounds the same */
  transpose: number;
  /** a line about what is heard, when it is not what is printed */
  note: string;
  pageWidth: number;
  pageHeight: number;
  /** the height of one staff, in page units */
  staff: number;
  /** the element the pages, each with its `.playhead`, are in */
  stage: () => HTMLElement | null;
  /** the measure to play from, just asked for; `stamp` tells one asking from the next */
  jump: { measure: number; stamp: number } | null;
  /** the jump was made: it is not to be made again, by the player of the next part for one */
  onJumped: () => void;
  /** the speed, as a share of the written tempo; it belongs to the song, so every part has the same */
  speed: number;
  /** whether the chord symbols are played */
  chords: boolean;
  /** the speed was changed; `settled` is false while the slider is still being moved */
  onSpeed: (speed: number, settled: boolean) => void;
  onChords: (on: boolean) => void;
  onClose: () => void;
}) {
  const [playing, setPlaying] = useState(false);
  const [measure, setMeasure] = useState(1);
  const player = useMemo(() => new Player(playback, transpose, () => setPlaying(false)), [playback, transpose]);
  const hasChords = useMemo(() => playback.notes.some((n) => n.chord), [playback]);
  const following = useRef(playing);
  following.current = playing;

  // The piano is fetched as the player opens, to be there by the time Play is pressed.
  useEffect(() => { preparePiano(); }, []);

  useEffect(() => {
    player.setSpeed(speed);
    player.setChords(chords);
    return () => player.close();
  }, [player]);

  // The playhead, drawn on every screen refresh from the audio clock.
  useEffect(() => {
    let frame = 0;
    let system = '';
    let shown = 0;
    let count = 0;
    const heads = () => [...(stage()?.querySelectorAll<HTMLElement>('.playhead') ?? [])];
    const draw = () => {
      frame = requestAnimationFrame(draw);
      const spot = spotAt(playback.frames, player.heard + (player.playing ? SCREEN * player.speed : 0), playback.duration);
      let head: HTMLElement | undefined;
      heads().forEach((each, page) => {
        each.hidden = !spot || page !== spot.page;
        if (!each.hidden) head = each;
      });
      if (!spot || !head) return;
      head.style.left = `${(100 * spot.x) / pageWidth}%`;
      const here = `${spot.page}:${spot.y}`;
      if (here !== system) {
        head.style.top = `${(100 * (spot.y - staff * 0.35)) / pageHeight}%`;
        head.style.height = `${(100 * (spot.height + staff * 0.7)) / pageHeight}%`;
      }
      if (spot.measure !== shown) setMeasure((shown = spot.measure));
      // Keep it in view: a new line of music is brought to the middle, and a
      // zoomed page is moved along when the playhead runs off its side.
      if (following.current) {
        if (here !== system) head.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' });
        else if (++count % 20 === 0) {
          const view = head.closest('.scroller')?.getBoundingClientRect();
          const at = head.getBoundingClientRect();
          if (view && (at.left < view.left + 24 || at.left > view.right - 24)) head.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' });
        }
      }
      system = here;
    };
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      heads().forEach((each) => { each.hidden = true; });
    };
  }, [player, playback, pageWidth, pageHeight, staff]);

  // The screen stays on while the music plays.
  useEffect(() => {
    if (!playing) return;
    let lock: { release(): Promise<void> } | null = null;
    let gone = false;
    const wake = (navigator as Navigator & { wakeLock?: { request(type: 'screen'): Promise<{ release(): Promise<void> }> } }).wakeLock;
    wake?.request('screen').then((got) => {
      if (gone) got.release().catch(() => {});
      else lock = got;
    }).catch(() => {});
    return () => {
      gone = true;
      lock?.release().catch(() => {});
    };
  }, [playing]);

  const play = () => {
    setPlaying(true);
    player.play().catch(() => setPlaying(false));
  };
  const pause = () => {
    player.pause();
    setPlaying(false);
  };

  useEffect(() => {
    if (!jump) return;
    onJumped();
    const time = timeOfMeasure(playback.frames, jump.measure);
    if (time === null) return;
    player.seek(time);
    play();
  }, [jump?.stamp]);

  const changeSpeed = (next: number, settled: boolean) => {
    const value = playSpeed(next);
    // the music starts again from where it is at the new speed: not twice for one value
    if (value !== player.speed) player.setSpeed(value);
    onSpeed(value, settled);
  };

  return (
    <div class="sheet player" role="dialog" aria-label="Play">
      <div class="player-row">
        <button class="icon" aria-label="Back to the start" onClick={() => player.seek(0)}>
          <svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor" aria-hidden="true"><rect x="2" y="3" width="2.5" height="12" rx="1" /><path d="M15.5 3.6v10.8a.7.7 0 0 1-1.1.6L6.3 9.6a.7.7 0 0 1 0-1.2l8.1-5.4a.7.7 0 0 1 1.1.6Z" /></svg>
        </button>
        <button class="primary play" onClick={playing ? pause : play}>
          {playing ? (
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><rect x="2.5" y="2" width="4" height="12" rx="1" /><rect x="9.5" y="2" width="4" height="12" rx="1" /></svg>
          ) : (
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M3.5 2.3v11.4a.7.7 0 0 0 1.1.6l8.7-5.7a.7.7 0 0 0 0-1.2L4.6 1.7a.7.7 0 0 0-1.1.6Z" /></svg>
          )}
          {playing ? 'Pause' : 'Play'}
        </button>
        <p class="where" role="status">Measure {measure}</p>
        <button onClick={onClose}>Done</button>
      </div>
      <div class="size-row">
        <span class="speed">Speed <span class="size-value">{Math.round(speed * 100)}%</span></span>
        <button aria-label="Slower" disabled={speed <= MIN_SPEED} onClick={() => changeSpeed(speed - STEP, true)}>−</button>
        <input
          type="range"
          aria-label="Speed, in percent of the written tempo"
          min={MIN_SPEED * 100}
          max={MAX_SPEED * 100}
          step={STEP * 100}
          value={Math.round(speed * 100)}
          onInput={(e) => changeSpeed(Number(e.currentTarget.value) / 100, false)}
          onChange={(e) => changeSpeed(Number(e.currentTarget.value) / 100, true)}
        />
        <button aria-label="Faster" disabled={speed >= MAX_SPEED} onClick={() => changeSpeed(speed + STEP, true)}>+</button>
      </div>
      {(hasChords || note) && (
        <div class="player-row">
          {hasChords && (
            <label class="check">
              <input
                type="checkbox"
                checked={chords}
                onChange={(e) => {
                  player.setChords(e.currentTarget.checked);
                  onChords(e.currentTarget.checked);
                }}
              />
              Chords
            </label>
          )}
          {note && <p class="hint where">{note}</p>}
        </div>
      )}
    </div>
  );
}
