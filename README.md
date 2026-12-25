# musescore-utils

Tools for turning lead sheets into the coloured C / Bb / Eb parts used in the
Oficina de Choro folders: big pitch-name noteheads coloured by pitch, a title
per instrument, the `Tom:` line, and section marks.

There are two of them, and they make the same thing.

| Folder | What it is | Needs |
| --- | --- | --- |
| [`app/`](app/) | **Choro Parts**, an app for the phone and the tablet. Give it a MusicXML file and it makes the three parts on the device, shows them, and exports PDFs. | Nothing but a browser. MuseScore's engraving engine runs inside the app. |
| [`desktop/`](desktop/) | The original Windows tool: a MuseScore plugin plus commands that drive MuseScore Studio's own window to produce the parts of an open score or of a whole folder. | MuseScore Studio 4.6 on Windows, at the screen layout it was measured on. |

The app is the way forward. The desktop tool is kept as it was; see
[`desktop/README.md`](desktop/README.md) for how to run it (from inside
`desktop/`, as `uv run musescore-tui`).

## From a PDF to the parts

Neither tool reads a PDF itself. The conversion is done by hand on
[musescore.com](https://musescore.com/upload?format=PDF), which has no interface a program
is allowed to use:

1. upload the PDF there and wait for the converted score;
2. download it as **MusicXML** (`.mxl`);
3. import that file in the app.
