import { useEffect, useState } from 'preact/hooks';
import { PARTS, type PartId } from '../core/music';
import { MAX_PAINT_STRENGTH, MIN_PAINT_STRENGTH, PAINT_COLORS, PAINT_STRENGTH, paintStrength, type Paint } from '../core/paint';
import { rememberPaintStrength } from './prefs';

const percent = (strength: number) => Math.round(strength * 100);

/** One round swatch per paint colour. */
export function Swatches({ label, chosen, onPick }: {
  label: string; chosen: string | undefined; onPick: (hex: string) => void;
}) {
  return (
    <div class="swatches" role="group" aria-label={label}>
      {PAINT_COLORS.map(({ name, hex }) => (
        <button
          key={hex}
          class={chosen === hex ? 'swatch on' : 'swatch'}
          style={{ '--paint': hex }}
          aria-label={name}
          aria-pressed={chosen === hex}
          onClick={() => onPick(hex)}
        />
      ))}
    </div>
  );
}

/**
 * What is painted behind the bars, changed with the score still in view.
 * Single bars are painted by tapping them, not here.
 */
export function PaintBar({ paint, part, lanes, sections, strength, onPreview, onChange, onClose }: {
  paint: Paint;
  /** the part on screen: painted lines belong to one part */
  part: PartId;
  /** the name of each line of the score; one entry for a lead sheet */
  lanes: string[];
  /** whether any section mark is set */
  sections: boolean;
  /** how much of the colour shows now, 0 to 1 */
  strength: number;
  /** the strength under the finger while the slider moves, to show on the score; null when it is let go */
  onPreview: (strength: number | null) => void;
  onChange: (paint: Paint) => void;
  onClose: () => void;
}) {
  // The slider shows on the score as it moves and is kept when it is let go.
  const [draft, setDraft] = useState(strength);
  useEffect(() => setDraft(strength), [strength]);
  const slide = (value: number) => {
    const next = paintStrength({ strength: value });
    setDraft(next);
    onPreview(next);
  };
  const keep = (value: number) => {
    const next = paintStrength({ strength: value });
    setDraft(next);
    onPreview(null);
    rememberPaintStrength(next);
    if (next !== paint.strength) onChange({ ...paint, strength: next });
  };

  const here = paint.lanes?.[part] ?? {};
  const painted = Object.keys(paint.bars ?? {}).length;
  const setLane = (staff: number, color: string | null) => {
    const next = { ...here };
    if (color) next[staff] = color;
    else delete next[staff];
    onChange({ ...paint, lanes: { ...paint.lanes, [part]: next } });
  };

  return (
    <div class="sheet paintbar" role="dialog" aria-label="Paint">
      <label class="check">
        <input type="checkbox" checked={!!paint.sections} onChange={(e) => onChange({ ...paint, sections: e.currentTarget.checked })} />
        Paint each section in its colour
      </label>
      {paint.sections && !sections && <p class="hint">No section is marked yet: tap a measure to start one.</p>}

      {lanes.length > 1 && (
        <fieldset>
          <legend>Lines in the {PARTS[part].label} part</legend>
          <div class="lanes">
            {lanes.map((given, staff) => {
              const name = given || `Line ${staff + 1}`;
              return (
                <div key={staff} class="lane" role="group" aria-label={name}>
                  <span class="lane-name">{name}</span>
                  <span class="lane-colors">
                    <button class={here[staff] ? 'dab none' : 'dab none on'} aria-label="No colour" aria-pressed={!here[staff]} onClick={() => setLane(staff, null)} />
                    {PAINT_COLORS.map(({ name: color, hex }) => (
                      <button
                        key={hex}
                        class={here[staff] === hex ? 'dab on' : 'dab'}
                        style={{ '--paint': hex }}
                        aria-label={color}
                        aria-pressed={here[staff] === hex}
                        onClick={() => setLane(staff, hex)}
                      />
                    ))}
                  </span>
                </div>
              );
            })}
          </div>
        </fieldset>
      )}

      <div class="strength">
        <div class="spread">
          <p>
            Colour strength <span class="size-value">{percent(draft)}%</span>
          </p>
          {draft !== PAINT_STRENGTH && <button class="quiet" onClick={() => keep(PAINT_STRENGTH)}>Reset to {percent(PAINT_STRENGTH)}%</button>}
        </div>
        <div class="size-row">
          <button aria-label="Paler" disabled={draft <= MIN_PAINT_STRENGTH} onClick={() => keep(draft - 0.01)}>−</button>
          <input
            type="range"
            aria-label="Colour strength, in percent"
            min={percent(MIN_PAINT_STRENGTH)}
            max={percent(MAX_PAINT_STRENGTH)}
            step={1}
            value={percent(draft)}
            onInput={(e) => slide(Number(e.currentTarget.value) / 100)}
            onChange={(e) => keep(Number(e.currentTarget.value) / 100)}
          />
          <button aria-label="Stronger" disabled={draft >= MAX_PAINT_STRENGTH} onClick={() => keep(draft + 0.01)}>+</button>
        </div>
      </div>

      <p class="hint">
        To paint one bar, tap it. Paint shows here and in the PDFs; a MuseScore file cannot carry it.
      </p>
      <div class="row end">
        {painted > 0 && (
          <button onClick={() => onChange({ ...paint, bars: {} })}>
            Clear {painted === 1 ? 'the painted bar' : `the ${painted} painted bars`}
          </button>
        )}
        <button class="primary" onClick={onClose}>Done</button>
      </div>
    </div>
  );
}
