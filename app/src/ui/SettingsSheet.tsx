import { useState } from 'preact/hooks';
import { IN_C, INSTRUMENTS, KEYS, PART_IDS, type PartId } from '../core/music';
import { planPart, withCollective, type PianoMode, type Song } from '../core/song';

export function SettingsSheet({ song, fresh, onSave, onCancel }: {
  song: Song; fresh: boolean; onSave: (song: Song) => void; onCancel: () => void;
}) {
  const [draft, setDraft] = useState(song);
  const set = (patch: Partial<Song>) => setDraft((d) => ({ ...d, ...patch }));
  const toggleTarget = (key: PartId) => {
    const targets = PART_IDS.filter((k) => (k === key ? !draft.targets.includes(k) : draft.targets.includes(k)));
    if (targets.length) set({ targets });
  };
  const valid = draft.name.trim().length > 0;

  return (
    <div class="backdrop" onClick={(e) => e.target === e.currentTarget && onCancel()}>
      <form
        class="sheet settings"
        role="dialog"
        aria-label="Song settings"
        onSubmit={(e) => { e.preventDefault(); if (valid) onSave({ ...draft, name: draft.name.trim() }); }}
      >
        <h2>{fresh ? 'Check before making the parts' : 'Song settings'}</h2>

        <label>
          Song name
          <input value={draft.name} onInput={(e) => set({ name: e.currentTarget.value })} required />
        </label>

        <fieldset>
          <legend>The imported score is written for</legend>
          <div class="choice">
            {KEYS.map((key) => (
              <button type="button" key={key} class={draft.sourceKey === key ? 'on' : ''} aria-pressed={draft.sourceKey === key} onClick={() => set({ sourceKey: key })}>
                {INSTRUMENTS[key].label}
              </button>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend>Parts to make</legend>
          <div class="choice">
            {PART_IDS.map((key) => (
              <button type="button" key={key} class={draft.targets.includes(key) ? 'on' : ''} aria-pressed={draft.targets.includes(key)} onClick={() => toggleTarget(key)}>
                {key}
              </button>
            ))}
          </div>
          <p class="hint">{IN_C} is the song moved to the key of C, whatever key it is in.</p>
        </fieldset>

        <label class="check">
          <input type="checkbox" checked={draft.collective} onChange={(e) => setDraft((d) => withCollective(d, e.currentTarget.checked))} />
          Composição Coletiva (Oficina de Choro)
        </label>

        <label>
          Subtitle
          <input value={draft.subtitle} onInput={(e) => set({ subtitle: e.currentTarget.value })} placeholder="Composição Coletiva 7/10/2025" />
        </label>
        <label>
          Composer
          <input value={draft.composer} onInput={(e) => set({ composer: e.currentTarget.value })} />
        </label>
        <label>
          Lines above the key (optional)
          <textarea rows={2} value={draft.notes} onInput={(e) => set({ notes: e.currentTarget.value })} placeholder={'Choro\nForma: AA BB A'} />
        </label>

        <fieldset>
          <legend>Key line</legend>
          <div class="checks">
            <label class="check">
              <input type="checkbox" checked={draft.minor} onChange={(e) => set({ minor: e.currentTarget.checked })} />
              The piece is in a minor key
            </label>
            <label class="check">
              <input type="checkbox" checked={draft.dual} onChange={(e) => set({ dual: e.currentTarget.checked })} />
              Name the relative key too
            </label>
          </div>
          <p class="hint">
            {draft.targets.map((key) => `${key}: ${planPart(draft, key).tom}`).join('   ·   ')}
          </p>
        </fieldset>

        <label>
          Eb and Bb instead of D# and A# (piano mode)
          <select value={draft.pianoMode} onChange={(e) => set({ pianoMode: e.currentTarget.value as PianoMode })}>
            <option value="c">In the C part only</option>
            <option value="all">In every part</option>
            <option value="none">Never</option>
          </select>
        </label>

        <div class="row end">
          <button type="button" onClick={onCancel}>Cancel</button>
          <button type="submit" class="primary" disabled={!valid}>{fresh ? 'Make the parts' : 'Save'}</button>
        </div>
      </form>
    </div>
  );
}
