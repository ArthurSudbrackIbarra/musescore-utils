import { useEffect, useRef, useState } from 'preact/hooks';
import { DEFAULT_STAFF_SPACE, MAX_STAFF_SPACE, MIN_STAFF_SPACE } from '../core/style';

const STEP = 0.001;
const clamp = (value: number) => Math.min(MAX_STAFF_SPACE, Math.max(MIN_STAFF_SPACE, Math.round(value * 1000) / 1000));

/**
 * The staff space of the song, changed with the score still in view.  The
 * parts are made again a moment after the last change, not on every step.
 */
export function StaffSpaceBar({ value, pages, onChange, onClose }: {
  value: number;
  /** pages of the part on screen, or null while it is being made again */
  pages: number | null;
  onChange: (staffSpace: number) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState(value);
  const commit = useRef(onChange);
  commit.current = onChange;

  useEffect(() => {
    if (draft === value) return;
    const timer = setTimeout(() => commit.current(draft), 400);
    return () => clearTimeout(timer);
  }, [draft, value]);

  const waiting = draft !== value || pages === null;

  return (
    <div class="sheet size" role="dialog" aria-label="Staff space">
      <div class="spread">
        <p>
          Staff space <span class="size-value">{draft.toFixed(3)} in</span>
        </p>
        <p class="hint" role="status">
          {waiting ? 'Updating…' : pages === 1 ? 'Fits on 1 page' : `${pages} pages`}
        </p>
      </div>
      <div class="size-row">
        <button aria-label="Smaller" disabled={draft <= MIN_STAFF_SPACE} onClick={() => setDraft((d) => clamp(d - STEP))}>−</button>
        <input
          type="range"
          aria-label="Staff space in inches"
          min={MIN_STAFF_SPACE}
          max={MAX_STAFF_SPACE}
          step={STEP}
          value={draft}
          onInput={(e) => setDraft(clamp(Number(e.currentTarget.value)))}
        />
        <button aria-label="Larger" disabled={draft >= MAX_STAFF_SPACE} onClick={() => setDraft((d) => clamp(d + STEP))}>+</button>
      </div>
      <p class="hint">Smaller fits more measures on a line; larger makes the notes bigger. It applies to all the parts.</p>
      <div class="row end">
        <button disabled={draft === DEFAULT_STAFF_SPACE} onClick={() => setDraft(DEFAULT_STAFF_SPACE)}>
          Reset to {DEFAULT_STAFF_SPACE.toFixed(3)}
        </button>
        <button class="primary" onClick={onClose}>Done</button>
      </div>
    </div>
  );
}
