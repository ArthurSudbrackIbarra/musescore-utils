# musescore-utils

Tools for turning MuseScore lead sheets into the coloured C / Bb / Eb parts used
in the Oficina de Choro folders.

- **`plugins/easy_colorful_notation.qml`** – MuseScore plugin: big pitch-name
  coloured noteheads, one canonical spelling per pitch. No transposition.
- **`make-parts`** – drives MuseScore itself to produce the C, Bb and Eb version
  of the **open** score (titles, transposition, plugin, `.mscz` + `.pdf`, filed
  in the right folder).
- **`make-parts-batch`** – the same thing for **every score in a folder**, opened
  one after another. This is the one for restyling a pile of old scores.
- **`collect-parts`** – gathers the files made in the last hour (or day, or
  whatever window you give it) into one folder per key, ready to upload.
- **`musescore-tui`** – all three of those on one screen, in the terminal or in
  a browser. The nicest way in.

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

## 2. `musescore-tui` — everything on one screen

```bash
uv run musescore-tui
```

A [Textual](https://github.com/Textualize/textual) interface over the three
commands below. Pick what to do on the left, **Preview** to see exactly what
would happen, **Run** to do it, and watch it happen on the right:

```
 ○ MuseScore not running   it will be started when a run needs it      …\Oficina de Choro
 ╭─ what to do ───────────────────────╮ ╭─ plan and log ─────────────────────────────────╮
 │  Open score  Folder  Collect       │ │ Folder - Si Bemol                              │
 │ ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ │ │ #  Score          Key     Parts                │
 │ Folder                             │ │ 1  Cascatinha     Eb (-3) C                    │
 │  …\Oficina de Choro\Si Bemol       │ │ 2  Cheguei        C (+0)  C                    │
 │   Dó    Si Bemol    Mi Bemol       │ │ 3  Cochichando    Cm (-3) C                    │
 │ 14 score(s) in there               │ │                                                │
 │ Written for                        │ │ [1/14] (Bb) Cascatinha.mscz                    │
 │ ▐●▌ C - Flauta                     │ │ edit title: 'Cascatinha (C - Flauta)'          │
 │ ▐ ▌ Bb - Sax Tenor                 │ │ transpose Major second down (-2 semitones)     │
 │ ▐ ▌ Eb - Sax Alto                  │ │ key on screen: index=5 -> -2 fifths            │
 │ Targets                            │ │ edit lyricist: 'Tom: F'                        │
 │ ▐X▌ C - Flauta                     │ │   ok in 44s                                    │
 │ ▐ ▌ Bb - Sax Tenor                 │ │                                                │
 │ ▐ ▌ Eb - Sax Alto                  │ │ score 2 of 14: Cheguei ▐▉▉▉▉▉▏         ▏ 14%   │
 ╰────────────────────────────────────╯ ╰────────────────────────────────────────────────╯
  p Preview   r Run   s Stop   ^l Clear log   f1 Help   q Quit
```

- The three tabs are the three commands, with every flag they take as a field —
  `--collective`, `--targets`, `--minor`, piano mode, the library, the UI-wait
  multiplier, all of it. Nothing new happens here that the commands cannot do.
- **Preview** builds the very same plan `--dry-run` prints, and refuses in the
  same places: no score open, a folder that is not there, a window that parses
  to nothing.
- **Run** asks once, counts down from three, and then drives MuseScore on a
  worker thread — so the log, the progress bar and its ETA keep moving while the
  clicking happens.
- **Stop** (`s`) lets the score in hand finish and goes no further, so nothing
  is left half-written. To abort *now*, slam the pointer into a screen corner:
  pyautogui's failsafe stops the run where it stands and the TUI says so.
- While a run is going, `q` and `r` are switched off. A stray keystroke that
  lands on the terminal instead of MuseScore cannot close the app or start a
  second run on top of the first.
- The strip under the header says whether MuseScore is up and which score it has
  open, refreshed every couple of seconds.
- Keys: `p` preview · `r` run · `s` stop · `1` `2` `3` tabs · `ctrl+l` clear the
  log · `f1` help · `ctrl+p` the command palette, where the themes live.

### In a browser

```bash
uv sync --extra web
uv run musescore-tui --web
```

Then open `http://localhost:8000`. The browser is only the screen: the app, and
the MuseScore it drives, still run on this machine.

---

## 3. `make-parts` — one open score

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
4. run the Easy Colorful Notation plugin — with **piano mode for the C part**,
   since that is the one piano and guitar players read;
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

Afterwards each saved `.mscz` is re-opened and checked: the texts it should
have, exactly one of each, and a key signature matching what the Transpose
dialog reported.

### What happens to each text

Every one of them is **added or edited automatically** — the four frame texts are
located on the page and whichever is missing is created through Add ▸ Text.

| text | what it ends up saying |
| --- | --- |
| title | `<song> (Bb - Sax Tenor)` — the song name comes from `--song`, else from the score's own title with any such suffix stripped |
| subtitle | only touched with `--collective` / `--subtitle`. `--collective` writes `Composição Coletiva`, **keeping the date** the old subtitle had: `Composição coletiva da Oficina de Choro do dia 15/07/2026` becomes `Composição Coletiva 15/07/2026` |
| composer | only touched with `--collective` / `--composer` (`Oficina de Choro`) |
| lyricist | `Tom: <key>`, in whichever frame text the score keeps that in (the lyricist style, or a plain frame text where a score uses one). Anything already there that is **not** a key statement — the style of the piece, `Choro`, `Maxixe`, a `Forma:` line — is kept, and the key goes on a new line under it. Minor keys and relative pairs carry over; see *What it takes from each score* |

### How the key is detected

The `Tom:` text needs the key *this part* is written in, so it is read from the
score itself rather than guessed: Tools ▸ Transpose ▸ *To Key* always opens on
the score's current key, and its 15 entries run C♭ to C♯ in fifths order. The
dropdown's text cannot be read without OCR, but its popup opens with the current
entry highlighted, so pressing Up until the popup stops changing counts exactly
how far that entry is from the top — that count *is* the key. Nothing is
committed: the popup is dismissed with Escape and the dialog cancelled.

This is why the lyricist is written after transposing, not before.

Two things the dialog does not say, though. It reports the key in **concert
pitch**, so a staff whose instrument transposes - a B flat clarinet, a trumpet,
a tenor sax, which 11 of the pieces in the library use - is *written* two fifths
away from what it shows; the score's own `actualKey` gives that offset, and it is
added on. And any reading can be off, so once the file is saved it is read back
and **the file has the last word**: if its key signature disagrees with the text,
the text is corrected and saved again before the PDF is made from it.

### Requirements

- MuseScore Studio 4.6 at 100 % display scaling, with the score open — if
  MuseScore is not running it is started and waited for (its startup splash is
  not mistaken for the score window); set `MUSESCORE_EXE` if it is installed
  somewhere unusual
- the score window maximised (it is re-maximised automatically if MuseScore
  restored it to some other geometry, since every coordinate is an offset from
  the window's own corner)
- `View ▸ Show frames` — turned on automatically when it is off (a fresh
  MuseScore session starts that way), because the dashed frame border is how the
  title, composer and lyricist texts are found; without it the run stops rather
  than guess
- [uv](https://docs.astral.sh/uv/); everything else is installed by `uv run`

Check the plan before committing to it — it prints every path, title and
transposition, and flags files it would replace:

```bash
uv run make-parts --source-key C --collective --dry-run
```

A full run takes about 2 minutes and drives the real mouse and keyboard: **hands
off until it finishes**. Slam the pointer into a screen corner to abort.

---

## 4. `make-parts-batch` — a whole folder

```bash
uv run make-parts-batch "…\Partituras\Oficina de Choro\Si Bemol" --source-key Bb --targets C
```

Every `.mscz` under the folder (recursively) is opened in MuseScore and put
through exactly the routine above, then closed again. Nothing is skipped for
being named like our own output — the command above is the main way this gets
used: point it at a folder of finished Bb parts and get the C ones out. Only
MuseScore's own `.mscbackup` copies are ignored.

- **`--source-key` is required and applies to all of them**: it says which
  instrument the scores in the folder are written for, and so how far each pass
  has to transpose. One folder per key — and if some of the scores found sit
  under another key's folder, the plan says so before anything runs.
- `--targets C` to produce only the keys that are missing.
- `--skip-existing` skips a score whose output files are all there already, so a
  batch that died half way can just be run again.
- A score that fails is reported and the batch carries on (`--stop-on-error` to
  stop instead); three failures in a row abort the run, since by then it is the
  setup that is wrong and not the files.
- `--limit 2` to try it on the first couple first.
- `--collective` works here too, for a folder of new collective pieces. Leave it
  off when restyling scores that are already filed: their subtitle and composer
  are already right, and `--collective` would overwrite them — a subtitle like
  *"Homenagem … / Composição Coletiva 21/05/2025"* would lose the homage line.

### What it takes from each score

A score already filed in the library keeps **the name it is filed under**, read
off its file name (`(Bb) (Composição Coletiva) Ache O Pato` → the folder
`(Composição Coletiva) Ache O Pato`). Titles drift from folder names — that same
score is titled *"Ache o Pato!"* — and a name built from the title would file the
C version in a second folder beside the first. The title *text* still follows the
score's own title.

The `Tom:` line is rewritten from the key read off the Transpose dialog, but
*how* each score states its key is kept, because transposing changes none of it:

| the score says | it becomes (C part from a Bb part in G) |
| --- | --- |
| `Tom: G` | `Tom: F` |
| `Maxixe (G)` — the older style-and-key convention | `Maxixe` + `Tom: F` |
| `Tom: Em` | `Tom: Dm` — minor, because it already was |
| `Tom: Bm/D` / `Bolero (E/C#m)` — a relative pair | `Tom: Am/C` / `Bolero` + `Tom: D/Bm` |
| `Forma: AA BB A CC A Coda` | kept, with the key on the line below |

`--minor` still forces minor for every score, for a folder whose scores never
said so themselves.

A batch can start from nothing: if MuseScore is not running it is launched, and
since it comes up with no score open, the run opens its own files anyway.

Old files bring up MuseScore's **"this file was last saved in MuseScore 3.x"**
notice, in a couple of different sizes. It is clicked through automatically: the
OK button is the one accent-blue thing on the dialog, so it is found by colour
rather than by a memorised position (with Enter as a fallback). Ticking *Don't
ask again* yourself once makes MuseScore stop asking altogether.

MuseScore 3 files are read for their title, composer and key signature too — the
old `<style>Title</style>` spelling and `<accidental>` key signatures included.

---

## 5. Where the files go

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

Nothing else is written. To gather up what a run produced, see
[`collect-parts`](#6-collect-parts--what-was-just-made) below.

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

---

## 6. `collect-parts` — what was just made

The library is filed by key and by score, which is the right place for the files
and a poor place to answer "what do I still have to upload?". This walks it for
`.mscz` and `.pdf` files touched inside a time window and copies them into one
fresh folder, **flat, one sub-folder per key**:

```bash
uv run collect-parts 1h
```

```
%USERPROFILE%\Documents\musescore-utils uploads\2026-08-21 20-42-36 (last 1h)\
  C\    (C) Deu Samba.mscz    (C) Deu Samba.pdf    (C) Os Boêmios.mscz    …
  Bb\   (Bb) Deu Samba.mscz   (Bb) Deu Samba.pdf   …
  Eb\   (Eb) Deu Samba.mscz   (Eb) Deu Samba.pdf   …
```

One key per folder and no nesting, so Ctrl+A inside `C\` selects exactly the C
parts to drop into Drive. Windows the argument accepts:

| Window | Means |
| --- | --- |
| `1h` (default), `90m`, `2d`, `1w` | the last that much |
| `1h30m`, `2d6h` | the units add up |
| `6` | a bare number is hours |
| `today`, `yesterday` | since midnight / since yesterday midnight |
| `2026-08-21 09:00`, `09:00`, `2026-08-21` | since that moment |
| `all` | the whole library, however old |

Which key a file belongs to comes from its name (`(Bb) …`) and, for a file
without that prefix, from the key folder it sits under (`Si Bemol` → `Bb`).
Anything with neither goes to `Outros`. Two scores of the same name land as
`Name.mscz` and `Name (2).mscz` rather than on top of each other, and the run
says which ones it renamed.

Only the **modification** time is looked at. A file that was just created has a
fresh one too, while the creation time Windows reports says when *this machine*
got the file — OneDrive resets that on every re-download, which would make old
scores look new.

| Option | Purpose |
| --- | --- |
| `--dry-run` | list what would be copied and stop |
| `--open` | open the folder in Explorer when it is done |
| `--base-dir <path>` | search somewhere other than `…\Partituras\Oficina de Choro` |
| `--out <path>` | make the collection folder somewhere else |

It exits 1 when the window turned up nothing, so a script can tell.

---

## 7. Options

Both of the `make-parts` commands take these (`collect-parts` has its own,
listed with it above):

| Option | Purpose |
| --- | --- |
| `--collective` | collectively composed piece: composer `Oficina de Choro`, subtitle `Composição Coletiva` (+ any date the old subtitle carried), files named `(Bb) (Composição Coletiva) Song` |
| `--composer "..."` / `--subtitle "..."` | write these texts instead (implied by `--collective`) |
| `--targets Bb,Eb` | only build some keys (default `C,Bb,Eb`) |
| `--minor` | write every `Tom:` as a minor key (`A` → `F#m`); by default that follows what the score's own key line said |
| `--base-dir <path>` | somewhere other than `…\Partituras\Oficina de Choro` |
| `--piano-mode` / `--no-piano-mode` | piano mode for *every* key / for none, instead of just the C part |
| `--settle 1.5` | multiply every UI wait, for when MuseScore is being slow |
| `--dry-run`, `-y/--yes` | print the plan and stop / skip the confirmation |
| `--windows`, `--print-layout` | diagnostics, see *Calibration* |

`make-parts` only: `--source-key`, `--song`, `--score-name`, `--file <path.mscz>`
(read the song name from there instead of from the open score).
`make-parts-batch` only: the folder, `--limit`, `--skip-existing`,
`--stop-on-error`.

---

## 8. Safety

- The file a score came from is **never written to**: Save As moves the open
  document to the new path, so the original keeps whatever it had.
- Only the document the tool opened is ever closed, and only after checking its
  name — a score you have open beside it is left alone.
- Existing target files are replaced (the plan says so up front, and the Windows
  "replace it?" prompt is answered with *Yes*).
- Nothing is deleted, and a failure stops that score with the reason. In
  `make-parts` the score stays open with the edits made so far, so Ctrl+Z is
  enough to back out.

## 9. Calibration

Menu items and dialog controls are stored as offsets **inside their own window**
(`src/musescore_utils/layout.py`), and every window is located at run time
through the Win32 API, so nothing depends on where MuseScore sits on screen.
A MuseScore update can still move something inside a menu or dialog. If a run
fails with "the … menu did not open" or a click lands somewhere odd:

```bash
uv run make-parts --windows        # what MuseScore windows exist, and their rects
uv run make-parts --print-layout   # the measured offsets, as JSON
```

`MUSESCORE_EXE` (environment variable, or `musescore_exe` in `layout.json`) says
where MuseScore is installed, for starting it; without it the usual install roots
are searched and the highest-numbered MuseScore found wins.

Write the corrected numbers to `%USERPROFILE%\.musescore-utils\layout.json`
(same shape as `--print-layout`, only the keys you change) — they are merged
over the defaults at startup, no code change needed.

Measured against MuseScore Studio 4.6.5 on Windows 11, 1920×1080 at 100 %.

## 10. Layout of the code

| file | job |
| --- | --- |
| `cli.py` | the plan for one document, running its passes, verifying |
| `batch.py` | scanning a folder and driving `cli` over every score in it |
| `collect.py` | finding the files a run touched and copying them out by key |
| `tui/app.py` | the screen, the log, the confirmation and the one worker thread |
| `tui/forms.py` | one panel per command: its form, its plan, how it runs |
| `tui/app.tcss` | the styling, and the colours the keys are shown in |
| `app.py` | one method per step of the manual routine |
| `ui.py` | clicks, menus, dropdowns, dialogs, clipboard-based typing |
| `score_view.py` | reads the canvas pixels: page, title frame, text positions |
| `score_file.py` | reads `.mscz`/`session.json`; folder and file naming |
| `music.py` | instrument keys, intervals, key-signature names |
| `layout.py` | every measured coordinate, overridable via JSON |
| `win32.py` | window enumeration, activation, geometry, dialog controls |
