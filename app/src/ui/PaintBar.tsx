import { INSTRUMENTS, type Key } from '../core/music';
import { DEFAULT_LANE_COLOR, PAINT_COLORS, type Paint } from '../core/paint';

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
  /** the part on screen: a highlighted line belongs to one part */
  part: Key;
  /** the name of each line of the score; one entry for a lead sheet */
  lanes: string[];
  /** whether any section mark is set */
  sections: boolean;
  onChange: (paint: Paint) => void;
  onClose: () => void;
}) {
  const lane = paint.lanes?.[part];
  const painted = Object.keys(paint.bars ?? {}).length;
  const setLane = (staff: number | null, color = lane?.color ?? DEFAULT_LANE_COLOR) => {
    const others = { ...paint.lanes };
    delete others[part];
    onChange({ ...paint, lanes: staff === null ? others : { ...others, [part]: { staff, color } } });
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
          <legend>Highlight a line in the {INSTRUMENTS[part].label} part</legend>
          <div class="choice">
            <button class={lane ? '' : 'on'} aria-pressed={!lane} onClick={() => setLane(null)}>None</button>
            {lanes.map((name, staff) => (
              <button key={staff} class={lane?.staff === staff ? 'on' : ''} aria-pressed={lane?.staff === staff} onClick={() => setLane(staff)}>
                {name || `Line ${staff + 1}`}
              </button>
            ))}
          </div>
          {lane && <Swatches label="Colour of the highlighted line" chosen={lane.color} onPick={(hex) => setLane(lane.staff, hex)} />}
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
