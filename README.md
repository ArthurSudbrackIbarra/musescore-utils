# musescore-utils

Tools for turning one MuseScore lead sheet into the coloured C / Bb / Eb parts used
in the Oficina de Choro folders.

- **`plugins/easy_colorful_notation.qml`** – MuseScore plugin: big pitch-name
  coloured noteheads, one canonical spelling per pitch. No transposition.
- **`make-parts`** – Python automation: drives MuseScore itself to produce the
  C, Bb and Eb version of the open score (titles, transposition, plugin, `.mscz`
  + `.pdf`, filed in the right folder).

---

## 1. The plugin — Easy Colorful Notation

Every note gets a large pitch-name notehead coloured by pitch class
(C red, D green, E yellow, F navy, G orange, A cyan, B purple; sharps lighter),
plus `smallNoteMag = 2` and `stemWidth = 0.2`. Notes that are tied *into* stay
black and normal-sized, and accidentals and dots stay black.

Two things differ from the old *Easy Sax Notation*:

- **No transposition.** It only respells and restyles; transposing is done in
  MuseScore's own Tools ▸ Transpose (or by `make-parts`).
- **Piano mode** (a checkbox, off by default): spells `Eb` instead of `D#` and
  `Bb` instead of `A#` — those two pitches only, everything else stays sharp.
  Colour follows the *pitch*, not the spelling, so `Eb` is drawn in the `D#`
  colour and `Bb` in the `A#` colour. Enharmonics always share a colour now.

It restyles the **whole score** regardless of what is selected (it walks every
staff and voice with a cursor), so the old habit of pressing Ctrl+A first is no
longer needed.

### Install

```bash
cp plugins/easy_colorful_notation.qml "$USERPROFILE/OneDrive/Documentos/MuseScore4/Plugins/"
```

Then **restart MuseScore** — it compiles plugin QML once per session, so an
edited or newly copied plugin is only picked up on a restart. Enable it under
Home ▸ Plugins if it does not already show up in
Plugins ▸ Composing/arranging tools (it is enabled on this machine, in
`%LOCALAPPDATA%\MuseScore\MuseScore4\extensions\config.json`).

---

## 2. `make-parts` — the automation

```bash
uv run make-parts --source-key C --collective
```

`--source-key` is the key the **open score is already written in** (`C`, `Bb` or
`Eb`); it is asked interactively if omitted.

### One document, three passes

The score you have open is edited **in place**, three times over, and saved once
per key. It is never re-opened and never re-read from disk, so anything you
changed by hand before starting — including unsaved edits — is carried into all
three versions.

Pass 1 (the key the score is already in):

1. set the **title** to `<song> (C - Flauta)`;
2. set the **subtitle** and **composer** (only with `--collective`, or when
   `--subtitle` / `--composer` are given) — they say what the piece is, not what
   key it is in, so they are written once;
3. read the key off Tools ▸ Transpose and set the **lyricist** to `Tom: <key>`;
4. run the Easy Colorful Notation plugin;
5. File ▸ Save as ▸ *On your computer* → the target `.mscz`;
6. File ▸ Export ▸ PDF, *All parts combined in one file* → the target `.pdf`.

Passes 2 and 3 (the other two keys), continuing from where the last pass left
off:

1. re-set the **title** for the new key;
2. Ctrl+A, Tools ▸ Transpose ▸ *By interval* + direction, accidentals
   *Single ♯ and ♭ only*;
3. read the new key off Tools ▸ Transpose and re-set the **lyricist**;
4. run the plugin again — the notes moved, so they need recolouring;
5. save and export as above.

Transposition chains, so pass 3 moves on from pass 2 (C → Bb is a major second
up, then Bb → Eb is a perfect fourth down).

Every text is **added or edited automatically**: the title, subtitle, composer
and lyricist are located on the page, and whichever is missing is created
through Add ▸ Text instead. Afterwards each saved `.mscz` is re-opened and
checked — the four texts, exactly one of each, and a key signature matching what
the Transpose dialog reported.

### How the key is detected

The `Tom:` text needs the key *this part* is written in, so it is read from the
score itself rather than guessed: Tools ▸ Transpose ▸ *To Key* always opens on
the score's current key, and its 15 entries run C♭ to C♯ in fifths order. The
dropdown's text cannot be read without OCR, but its popup opens with the current
entry highlighted, so pressing Up until the popup stops changing counts exactly
how far that entry is from the top — that count *is* the key. Nothing is
committed: the popup is dismissed with Escape and the dialog cancelled.

This is why the lyricist is written after transposing, not before.

### Requirements

- MuseScore Studio 4.6 running, with the score open, at 100 % display scaling
- `View ▸ Show frames` on (that dashed frame border is how the title, composer
  and lyricist texts are located on the page)
- [uv](https://docs.astral.sh/uv/); everything else is installed by `uv run`

Check the plan before committing to it — it prints every path, title and
transposition, and flags files it would replace:

```bash
uv run make-parts --source-key C --collective --dry-run
```

A full run takes about 2 minutes and drives the real mouse and keyboard: **hands
off until it finishes**. Slam the pointer into a screen corner to abort.

### Options

| Option | Purpose |
| --- | --- |
| `--collective` | collectively composed piece: composer `Oficina de Choro`, subtitle `Composição Coletiva`, and files named `(Bb) (Composição Coletiva) Song` |
| `--composer "..."` / `--subtitle "..."` | write these texts instead (implied by `--collective`) |
| `--song "Deu samba"` | song name for the title; default is the score's current title minus any `(Bb - Sax Tenor)` suffix |
| `--score-name "..."` | folder / file base name, overriding the one built from the song name |
| `--targets Bb,Eb` | only build some keys (default `C,Bb,Eb`) |
| `--minor` | write `Tom:` as a minor key (`A` → `F#m`) |
| `--file <path.mscz>` | read the song name from this file instead of the open score |
| `--base-dir <path>` | somewhere other than `…\Partituras\Oficina de Choro` |
| `--piano-mode` | tick the plugin's piano mode (`Eb`/`Bb` instead of `D#`/`A#`) |
| `--settle 1.5` | multiply every UI wait, for when MuseScore is being slow |
| `--dry-run`, `-y/--yes` | print the plan and stop / skip the confirmation |
| `--windows`, `--print-layout` | diagnostics, see *Calibration* |

### Transposition and keys

Written interval between parts, taking the nearest octave, plus what happens to
the key signature (a source in A major):

| from → to | interval | direction | key |
| --- | --- | --- | --- |
| C → Bb | Major second | up | A → B |
| C → Eb | Minor third | down | A → F♯ |
| Bb → C | Major second | down | A → G |
| Bb → Eb | Perfect fourth | down | A → E |
| Eb → C | Minor third | up | A → C |
| Eb → Bb | Perfect fourth | up | A → D |

`Tom:` shows each part's **own** written key, matching the older scores in the
library (Ao Léu: `D` / `E` / `B`).

### Where files land

With `--collective`:

```
…\Partituras\Oficina de Choro\
  Dó\        (Composição Coletiva) Deu Samba\  (C) (Composição Coletiva) Deu Samba.mscz + .pdf
  Si Bemol\  (Composição Coletiva) Deu Samba\  (Bb) …
  Mi Bemol\  (Composição Coletiva) Deu Samba\  (Eb) …
```

and without it, `Dó\Deu Samba\(C) Deu Samba.mscz`. The name is the song in Title
Case; an existing folder is reused when its name only differs in case, accents or
repeated spaces, so `(Composição Coletiva)  Insatisfeita` does not get a twin.
Override the whole thing with `--score-name`.

### Safety

- The file the score came from is **never written to**: Save As moves the open
  document to the new path, so the original keeps whatever it had.
- Existing target files are replaced (the plan says so up front, and the Windows
  "replace it?" prompt is answered with *Yes*).
- Nothing is deleted, and a failure stops the run with the reason. The score
  stays open with the edits made so far, so Ctrl+Z is enough to back out.

### Calibration

Menu items and dialog controls are stored as offsets **inside their own window**
(`src/musescore_utils/layout.py`), and every window is located at run time
through the Win32 API, so nothing depends on where MuseScore sits on screen.
A MuseScore update can still move something inside a menu or dialog. If a run
fails with "the … menu did not open" or a click lands somewhere odd:

```bash
uv run make-parts --windows        # what MuseScore windows exist, and their rects
uv run make-parts --print-layout   # the measured offsets, as JSON
```

Write the corrected numbers to `%USERPROFILE%\.musescore-utils\layout.json`
(same shape as `--print-layout`, only the keys you change) — they are merged
over the defaults at startup, no code change needed.

Measured against MuseScore Studio 4.6.5 on Windows 11, 1920×1080 at 100 %.

### Layout of the code

| file | job |
| --- | --- |
| `cli.py` | plan, confirm, run each pass, verify the output |
| `app.py` | one method per step of the manual routine |
| `ui.py` | clicks, menus, dropdowns, dialogs, clipboard-based typing |
| `score_view.py` | reads the canvas pixels: page, title frame, text positions |
| `score_file.py` | reads `.mscz`/`session.json`; folder and file naming |
| `music.py` | instrument keys, intervals, key-signature names |
| `layout.py` | every measured coordinate, overridable via JSON |
| `win32.py` | window enumeration, activation, dialog controls |
