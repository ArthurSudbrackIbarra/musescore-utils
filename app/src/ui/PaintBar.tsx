import { PARTS, type PartId } from '../core/music';
import { PAINT_COLORS, type Paint } from '../core/paint';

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
export function PaintBar({ paint, part, lanes, sections, onChange, onClose }: {
  paint: Paint;
  /** the part on screen: painted lines belong to one part */
  part: PartId;
  /** the name of each line of the score; one entry for a lead sheet */
  lanes: string[];
  /** whether any section mark is set */
  sections: boolean;
  onChange: (paint: Paint) => void;
  onClose: () => void;
}) {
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
