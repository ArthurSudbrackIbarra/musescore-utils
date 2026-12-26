# Choro Parts

A phone and tablet app that makes the coloured C, Bb and Eb parts of a lead
sheet, plus one that is always in the key of C. Everything happens on the
device: there is no server and no MuseScore installation. Scores never leave it.

Pictures of it, and an example tune to try it with, are on the
[front page of the repository](../README.md).

## Using it

1. **Get a MusicXML file.** Convert the PDF on
   [musescore.com](https://musescore.com/upload?format=PDF) and download the result as
   MusicXML (`.mxl`). A score exported from MuseScore Studio as MusicXML works
   too. MuseScore's own `.mscz` files do not: the engine in the app is older
   than the MuseScore that writes them.
2. **Import MusicXML** in the app and check the settings it proposes:
   - the song name, read from the score's title;
   - which instrument the imported score is **written for** (C, Bb or Eb). This
     decides how far each part is transposed. A file that says its top line
     is for a Bb or an Eb instrument starts with that already chosen;
   - *Composição Coletiva*, which sets the composer to `Oficina de Choro` and
     the subtitle to `Composição Coletiva` plus whatever date the old subtitle
     carried;
   - minor key, relative pair (`Am/C`), and piano mode.
3. **Make the parts.** Each one takes a couple of seconds. Switch between them
   with the tabs. Besides the three instruments there is **Tom C**: the song
   moved, by the shortest way, to a key signature without sharps or flats (C, or
   Am for a piece marked as minor), whatever key it is in. A key change inside
   the piece moves along with it. *Parts to make* in the settings turns any of
   the four off.
4. **Tap a measure** to start a section there, and pick its letter. Marks are
   kept once and drawn in all the parts.
5. **Paint** puts a pale colour behind bars, to find your place at a glance:
   - *a bar*: tap it and pick a colour instead of a letter;
   - *each section in its colour*: one switch, under the **Paint** button;
   - *whole lines*, when the score has several (three solo lines, say): under
     **Paint**, give each line you want its own colour. These are chosen per
     part, so the flute part can show a different line from the sax parts.

   A bar painted by hand wins over its section, and a painted line keeps
   its own colour.

   *Colour strength*, a slider under **Paint**, sets how much of the colour
   shows, from 2% to 50% (7% to begin with). It is kept with the song, and a
   song where you never moved it takes the strength you chose last.

   Paint shows in the app and in the PDFs, at the same strength. A MuseScore file
   cannot carry it: MuseScore has no bar background.
6. **Staff space** (the button under the score) makes everything on the page
   bigger or smaller, the same setting as *Format → Page settings → Staff space*
   in MuseScore. A smaller one fits more measures on a line and can bring a
   score back to one page. The parts are made again as you change it, and the
   bar says how many pages the one on screen takes. It starts at 0.067 in.
7. **Play** (the triangle under the score) plays the part on screen, and a blue
   playhead moves over the score with the music: it stands on each note as that
   note sounds and follows the repeats.
   - *Tap a measure* to play from there. With the player closed, tapping a
     measure also offers **Play from here**, next to the section letters and
     the colours.
   - *Speed* goes from 40% to 150% of the written tempo. A score with no tempo
     mark plays at 120 quarter notes a minute.
   - *Chords* turns the chord symbols on and off.
   - The speed and the chords switch are kept with the song: they stay as you
     set them from one part to the next, and the next time you open the song.
   - The Bb and Eb parts are heard as those instruments sound them, not as they
     are printed, so all three sound the same and you can play along. Tom C is
     heard as printed.
   - The screen stays on while it plays.
8. **Export**: share or download one PDF or all of them, save a part as a
   MuseScore file to fix something on the desktop, or save everything as one zip
   with a folder per key (`Dó`, `Si Bemol`, `Mi Bemol`, `Tom C`).

Songs are kept on the device and open without a connection.

A score can **mix instruments**, a flute line over a tenor sax line, each
printed in its own key. When the file says which instrument each line is for,
every line is brought to read like the top one, so a part is in one key from
top to bottom and any of its lines can be played from it. A file that does not
say so (a converted PDF usually does not) keeps its lines as they are printed.

### What each part gets

The same things the desktop tool produced:

| | |
| --- | --- |
| noteheads | pitch name inside, twice the size, coloured by pitch (C red, D green, E yellow, F navy, G orange, A cyan, B purple; sharps a lighter shade). A note that is tied into stays black. |
| spelling | one per pitch, sharps only. Piano mode writes `Eb` and `Bb` instead of `D#` and `A#`, by default in the C part only. |
| title | `<song> (C - Flauta)`, `(Bb - Sax Tenor)`, `(Eb - Sax Alto)`, `(Tom C)` |
| key line | `Tom: <key>`, the key *that part* is written in, under any lines kept above it |
| section marks | a pin: the letter in white on a filled disc, on a line through the staff. A red, B blue, C green, D magenta, then E orange, F teal, G brown, H violet |
| file name | `(Bb) (Composição Coletiva) Deu Samba.pdf` |

## How it works

```
MusicXML ──▶ engine: import ──▶ base score (.mscx + style)      kept with the song
                                      │
              for each of C, Bb, Eb:  ▼
                 edit the XML: transpose, respell, colour, texts, section marks
                                      │
                                      ▼
                 engine: lay out ──▶ PDF, page images, where each measure sits
```

- The **engine** is MuseScore's own engraving code compiled to WebAssembly (the
  [`webmscore`](https://github.com/LibreScore/webmscore) package, MuseScore
  4.0). That is why the result looks like MuseScore printed it.
- The three parts are always derived from the one imported score plus the
  settings. Nothing is transposed twice.
- Transposition is done here, not by the engine: every note moves by the same
  number of semitones and takes the one spelling its pitch has, key signatures
  and chord symbols move by the matching number of fifths.
- **Playback.** When a part is laid out the engine also exports it as MIDI
  (when every note sounds, repeats played out) and as MusicXML (where every
  note sits in its measure). Together with where and when each measure starts,
  that gives the playhead a path that passes through every note at the moment
  it sounds. The notes are played with recordings of a piano
  ([`public/piano`](public/piano/README.md), 1.5 MB, kept for offline use like
  the rest of the app), and the playhead reads the same audio clock, less the
  time the sound takes to leave the device. Until the recordings are loaded,
  or if they cannot be, the browser's own synthesiser plays instead, shaped to
  sound like a piano.

| file | job |
| --- | --- |
| `src/core/music.ts` | instruments, intervals, key names |
| `src/core/texts.ts` | the key line, the collective subtitle, file names |
| `src/core/transform.ts` | everything done to the score's XML |
| `src/core/style.ts` | the house style (page, spacing, the big noteheads) and the staff space |
| `src/core/paint.ts` | where the painted bars go, worked out from where the engine put the bars and staves |
| `src/core/midi.ts` | reading the notes out of the MIDI file the engine writes |
| `src/core/playback.ts` | the notes to play and the path of the playhead |
| `src/core/pdf.ts` | drawing the paint into an exported PDF (with pdf-lib, loaded only then) |
| `src/core/song.ts` | a song and the plan for each of its parts |
| `src/engine/engine.ts` | talking to the engine |
| `src/store/db.ts` | songs and renderings on the device (IndexedDB) |
| `src/core/piano.ts` | which piano recording plays which note |
| `src/ui/player.ts` | playing the notes on the audio clock (Web Audio) |
| `src/ui/` | the screens |

## Running it

Needs [Node.js](https://nodejs.org) 20 or newer.

```bash
cd app
npm install
npm run dev        # http://localhost:5173
npm test
npm run build      # the finished app, in dist/
```

`npm test` also renders every MusicXML file found in `tests/local/` with the
real engine and writes PDFs and page images to `tests/local/out/`. That folder
is not committed, since the scores in it are someone's music.

## Getting it onto the phone and the tablet

**To try it**, with the laptop and the device on the same Wi-Fi:

```bash
npm run build
npm run preview -- --host
```

and open the `Network` address it prints in Chrome on the device. Importing,
viewing and exporting work this way. Installing, working offline and the share
sheet do not, because browsers only allow those over HTTPS.

**To keep it**, it has to be served over HTTPS. The workflow in
[`.github/workflows/deploy-app.yml`](../.github/workflows/deploy-app.yml) does
that with GitHub Pages: on every push to `main` that touches `app/` it runs the
tests, builds, and publishes `dist/`. It can also be started by hand from the
repository's *Actions* tab.

One-time setup, in the repository on GitHub:

1. *Settings → Pages → Build and deployment → Source*: choose **GitHub
   Actions**. GitHub only offers Pages for a private repository on a paid plan
   (GitHub Pro, which the Student Developer Pack includes). On the free plan
   the repository has to be public.
2. Merge to `main`, or run the workflow by hand.

The app is then at `https://<user>.github.io/musescore-utils/`. Open it once in
Chrome on the device and choose *Add to Home screen*. After that it starts like
an app and works without a connection.

The published site is public even when the repository is private: anyone with
the address can open the app. Only the app is there. The scores stay on the
device and are never uploaded.

Any other static host works too (Cloudflare Pages and Netlify take a private
repository for free): build with `npm run build` and serve `dist/`.

## Known limits

- **It has not been run on a phone or tablet yet**, only in a desktop browser at
  phone size. The engine is 17 MB and its speed and memory use on a real device
  are untested.
- The engine is MuseScore 4.0 from 2023 and is no longer maintained. Layout is
  close to current MuseScore but not identical.
- What musescore.com got wrong in the conversion stays wrong. There is no note
  editor: export the part as a MuseScore file, fix it on the desktop, export
  MusicXML and import it again.
- Courtesy accidentals added by hand in the source are dropped; accidentals are
  worked out again for each part.
- Every line is played on the piano, whatever instrument it is written for.
  Dynamics, articulations and a tempo that changes inside a measure are not
  followed, and a note held longer than five seconds dies away.
- Receiving a file through Android's share sheet is not implemented. Use the
  *Import MusicXML* button.

## Licence

The engine is GPL, so the app that ships it is GPL too (`GPL-3.0-or-later`).

The piano recordings are from the Salamander Grand Piano by Alexander Holm,
under [CC BY 3.0](http://creativecommons.org/licenses/by/3.0/); see
[`public/piano`](public/piano/README.md).
