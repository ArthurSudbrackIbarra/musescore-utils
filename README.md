# musescore-utils

Tools for turning a lead sheet into the coloured parts used in the Oficina de
Choro folders: one for C instruments, one for Bb, one for Eb, and one that is
always in the key of C. Every note carries its name and a colour, and the
sections of the tune are marked A, B, C.

The main one is **Choro Parts**, an app for the phone and the tablet.

**[Open Choro Parts](https://arthursudbrackibarra.github.io/musescore-utils/)**

<p align="center">
  <img src="docs/screenshots/tablet.png" width="520" alt="Choro Parts on a tablet: the C part of a tune, with coloured note names, section marks A and B, and each section painted in its colour">
</p>

## What Choro Parts does

You give it a MusicXML file and it makes the parts on the device. There is no
server and no account, and a score never leaves the phone.

- **Four parts from one file.** C (flute), Bb (tenor sax), Eb (alto sax), and
  **Tom C**, the tune moved to the key of C whatever key it is in.
- **Notes you can read from a distance.** Each notehead is twice the usual size,
  has the note's name inside, and is coloured by pitch.
- **Section marks.** Tap a bar and pick a letter: a pin with that letter goes on
  the bar in every part.
- **Paint.** A pale colour behind the bars, to find your place at a glance: a
  whole section, a single bar, or a whole line when the score has several. A
  slider sets how strong the colour is.
- **Listen.** The app plays the part on a piano, chords included, while a
  playhead moves over the score in time with the music. Tap a bar to play from
  there, and slow it down to learn a passage.
- **Page size.** One slider makes everything bigger or smaller, so a tune can be
  brought back to one page.
- **Export.** Share or download the PDFs, one or all four, or save the parts as
  MuseScore files.
- **Works offline.** It installs to the home screen, and songs stay on the
  device.

### One tune, four parts

The opening of the same tune, as each part prints it:

| C - Flauta | Bb - Sax Tenor |
| :---: | :---: |
| <img src="docs/screenshots/part-c.png" width="400" alt="The tune as the C part prints it, in F"> | <img src="docs/screenshots/part-bb.png" width="400" alt="The tune as the Bb part prints it, in G"> |
| **Eb - Sax Alto** | **Tom C** |
| <img src="docs/screenshots/part-eb.png" width="400" alt="The tune as the Eb part prints it, in D"> | <img src="docs/screenshots/part-tom-c.png" width="400" alt="The tune moved to the key of C"> |

### In the app

| Check before making the parts | A part | Tap a bar: play, a section or a colour |
| :---: | :---: | :---: |
| <img src="docs/screenshots/settings.png" width="250" alt="The settings of a song: its name, the instrument it is written for, and the parts to make"> | <img src="docs/screenshots/score.png" width="250" alt="The C part of a song, with a tab for each of the four parts"> | <img src="docs/screenshots/bar.png" width="250" alt="A bar is selected; below it, a button to play from there, the letters A to H to start a section there and eight colours to paint the bar"> |
| **Listen, with a playhead on the score** | **Paint whole lines** | **Export** |
| <img src="docs/screenshots/play.png" width="250" alt="The part while it plays: a blue line stands on the note being heard, and below are pause, the measure being played, the speed and a switch for the chords"> | <img src="docs/screenshots/lines.png" width="250" alt="A score with three lines; the first is painted blue and the third orange, each chosen from a row of colours next to the line's name, and below them a slider for the strength of the colour"> | <img src="docs/screenshots/export.png" width="250" alt="The export sheet: share or download one PDF or all four, save a MuseScore file, or save everything as one zip"> |

### Trying it

The tune in these pictures was made up for them:
[`docs/chorinho-de-exemplo.musicxml`](docs/chorinho-de-exemplo.musicxml).
Download it, open the app, and choose **Import MusicXML**.

How to use every feature, how the app works inside and how to run it yourself
are in [`app/README.md`](app/README.md).

## From a PDF to the parts

The app does not read a PDF itself. The conversion is done by hand on
[musescore.com](https://musescore.com/upload?format=PDF), which has no interface
a program is allowed to use:

1. upload the PDF there and wait for the converted score;
2. download it as **MusicXML** (`.mxl`);
3. import that file in the app.

## What is in this repository

| Folder | What it is | Needs |
| --- | --- | --- |
| [`app/`](app/) | **Choro Parts**, described above. | Nothing but a browser. MuseScore's engraving engine runs inside the app. |
| [`desktop/`](desktop/) | The original Windows tool: a MuseScore plugin plus commands that drive MuseScore Studio's own window to produce the parts of an open score or of a whole folder. | MuseScore Studio 4.6 on Windows, at the screen layout it was measured on. |
| [`docs/`](docs/) | The pictures on this page and the example tune. | |

The app is the way forward. The desktop tool is kept as it was; see
[`desktop/README.md`](desktop/README.md) for how to run it (from inside
`desktop/`, as `uv run musescore-tui`).

## Credits

The piano heard in the app is the Salamander Grand Piano, recorded by Alexander
Holm and used under [CC BY 3.0](http://creativecommons.org/licenses/by/3.0/);
see [`app/public/piano`](app/public/piano/README.md).
