import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import MuseScore 3.0

MuseScore {
      id: root
      title: "Easy Colorful Notation"
      description: qsTr("Applies big pitch-name colored noteheads: canonical sharps-only spelling (optionally Eb/Bb for piano) and enlarged colored noteheads. No transposition.")
      version: "2.0"
      categoryCode: "composing-arranging-tools"
      pluginType: "dialog"
      width: 460
      height: 300

      // ---- Synesthesia color mapping ----
      property string black : "#000000"

      property var baseColors : {
            "C": "#bd2727", // Red.
            "D": "#2e7d32", // Green.
            "E": "#a88f00", // Yellow.
            "F": "#0c4c80", // Navy blue.
            "G": "#bb630a", // Orange.
            "A": "#0e8d9b", // Cyan.
            "B": "#6122b3"  // Purple.
      }

      property var intensityMap : {
            "C": 0.3, "D": 0.3, "E": 0.25, "F": 0.5,
            "G": 0.25, "A": 0.25, "B": 0.25
      }

      // Canonical "sharps only" tonal pitch class for each pitch-class (0..11).
      // Index = pitch % 12. Values: C C# D D# E F F# G G# A A# B.
      property var canonicalTpcSharps : [14, 21, 16, 23, 18, 13, 20, 15, 22, 17, 24, 19]

      // Piano mode: same as above, but D# -> Eb (tpc 11) and A# -> Bb (tpc 12).
      // Every other pitch class keeps its sharp spelling.
      property var canonicalTpcPiano : [14, 21, 16, 11, 18, 13, 20, 15, 22, 17, 12, 19]

      // ---- Color helpers ----
      function getNoteInfo(tpc) {
            switch (tpc) {
                  case -1: return {note:"F", acc:-2};
                  case 0:  return {note:"C", acc:-2};
                  case 1:  return {note:"G", acc:-2};
                  case 2:  return {note:"D", acc:-2};
                  case 3:  return {note:"A", acc:-2};
                  case 4:  return {note:"E", acc:-2};
                  case 5:  return {note:"B", acc:-2};
                  case 6:  return {note:"F", acc:-1};
                  case 7:  return {note:"C", acc:-1};
                  case 8:  return {note:"G", acc:-1};
                  case 9:  return {note:"D", acc:-1};
                  case 10: return {note:"A", acc:-1};
                  case 11: return {note:"E", acc:-1};
                  case 12: return {note:"B", acc:-1};
                  case 13: return {note:"F", acc:0};
                  case 14: return {note:"C", acc:0};
                  case 15: return {note:"G", acc:0};
                  case 16: return {note:"D", acc:0};
                  case 17: return {note:"A", acc:0};
                  case 18: return {note:"E", acc:0};
                  case 19: return {note:"B", acc:0};
                  case 20: return {note:"F", acc:1};
                  case 21: return {note:"C", acc:1};
                  case 22: return {note:"G", acc:1};
                  case 23: return {note:"D", acc:1};
                  case 24: return {note:"A", acc:1};
                  case 25: return {note:"E", acc:1};
                  case 26: return {note:"B", acc:1};
                  case 27: return {note:"F", acc:2};
                  case 28: return {note:"C", acc:2};
                  case 29: return {note:"G", acc:2};
                  case 30: return {note:"D", acc:2};
                  case 31: return {note:"A", acc:2};
                  case 32: return {note:"E", acc:2};
                  case 33: return {note:"B", acc:2};
                  default: return {note:"C", acc:0};
            }
      }

      function getColorFromTPC(tpc) {
            var info = getNoteInfo(tpc);
            var base = baseColors[info.note];
            var intensity = intensityMap[info.note] || 0.25;
            if (info.acc > 0)
                  return Qt.lighter(base, 1 + (intensity * info.acc));
            else if (info.acc < 0)
                  return Qt.darker(base, 1 + (intensity * (-info.acc)));
            return base;
      }

      // tonal pitch class -> pitch class (0..11). C(14)->0, B(19)->11, A#(24)->10, ...
      function tpcToPc(tpc) {
            return ((((tpc - 14) * 7) % 12) + 12) % 12;
      }

      // Colors are keyed on the PITCH CLASS, always through its sharp spelling, so
      // enharmonics share one color: Eb is drawn exactly like D#, Bb like A#.
      function colorForPc(pc) {
            return getColorFromTPC(canonicalTpcSharps[pc]);
      }

      // ---- Main pipeline ----
      // Respell one note and give it a big colored pitch-name notehead.
      function applyToNote(note, spelling) {
            // Respell every note (incl. tied-into ones, so ties stay valid).
            //
            // tpc1 = concert spelling, tpc2 = written spelling. The DISPLAYED
            // staff line is absStep(tpc2, writtenPitch); on a transposing staff
            // (e.g. Alto Sax) writtenPitch != concert pitch, so tpc2 must follow
            // the WRITTEN pitch class, not the concert one. Deriving each tpc
            // from its own pitch class keeps both consistent (and is a no-op
            // difference on a concert staff, where tpc1 == tpc2).
            var concertPc = tpcToPc(note.tpc1);
            var writtenPc = tpcToPc(note.tpc2);
            note.tpc1 = spelling[concertPc];
            note.tpc2 = spelling[writtenPc];

            // Cosmetic changes: skip tied-into notes (keep them normal/black).
            // Color by the WRITTEN pitch class - that is the note the player
            // reads, and its pitch-name notehead shows that letter.
            if (note.tieBack == null) {
                  note.headScheme = NoteHeadScheme.HEAD_PITCHNAME;
                  note.small = true;
                  note.color = colorForPc(writtenPc);
                  // Leave accidental + dots BLACK on purpose (no recolor step).
            }
      }

      function stylize(pianoMode) {
            if (!curScore) {
                  statusLabel.text = "No score open. Open a score first.";
                  return;
            }

            var spelling = pianoMode ? canonicalTpcPiano : canonicalTpcSharps;

            curScore.startCmd();
            try {
                  // Walk the whole score with a cursor instead of relying on the
                  // selection: cmd("select-all") does nothing while this dialog
                  // holds the keyboard focus, and every note is meant to be
                  // restyled anyway.
                  var cursor = curScore.newCursor();
                  var count = 0;
                  for (var staff = 0; staff < curScore.nstaves; staff++) {
                        for (var voice = 0; voice < 4; voice++) {
                              cursor.rewind(0);            // also resets staffIdx/voice
                              cursor.staffIdx = staff;
                              cursor.voice = voice;
                              cursor.rewind(0);            // re-seek with the new track

                              while (cursor.segment) {
                                    var el = cursor.element;
                                    if (el && el.type === Element.CHORD) {
                                          var graces = el.graceNotes;
                                          for (var g = 0; g < graces.length; g++) {
                                                var gnotes = graces[g].notes;
                                                for (var gn = 0; gn < gnotes.length; gn++) {
                                                      applyToNote(gnotes[gn], spelling);
                                                      count++;
                                                }
                                          }
                                          var notes = el.notes;
                                          for (var n = 0; n < notes.length; n++) {
                                                applyToNote(notes[n], spelling);
                                                count++;
                                          }
                                    }
                                    cursor.next();
                              }
                        }
                  }

                  // --- Style (replicate big_notes.mss essentials) ---
                  curScore.style.setValue("smallNoteMag", 2);
                  curScore.style.setValue("stemWidth", 0.2);

                  curScore.endCmd();
                  cmd("escape");
                  statusLabel.text = "Done. " + count + " note(s) restyled"
                        + (pianoMode ? " (piano mode: Eb/Bb)." : " (sharps only).");
            } catch (e) {
                  curScore.endCmd(true); // roll back on error
                  statusLabel.text = "Error: " + e.toString();
            }
      }

      function closePlugin() {
            if (typeof quit === "function")
                  quit();          // MuseScore 4.4+ way
            else
                  Qt.quit();       // fallback for older builds
      }

      // ---- UI ----
      Pane {
            anchors.fill: parent
            padding: 16

            // Force readable colors regardless of the MuseScore theme.
            palette.window: "#ffffff"
            palette.windowText: "#1a1a1a"
            palette.text: "#1a1a1a"
            palette.base: "#ffffff"
            palette.button: "#e8e8e8"
            palette.buttonText: "#1a1a1a"
            palette.highlight: "#2d6cdf"
            palette.highlightedText: "#ffffff"
            palette.placeholderText: "#9a9a9a"

            background: Rectangle { color: "#ffffff" }

            ColumnLayout {
                  anchors.fill: parent
                  spacing: 10

                  Label {
                        text: "Easy Colorful Notation"
                        color: "#1a1a1a"
                        font.pixelSize: 18
                        font.bold: true
                  }

                  Label {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: "#666666"
                        text: "Respells every note with one canonical spelling and applies big "
                              + "pitch-name colored noteheads. Transposition is left untouched."
                  }

                  CheckBox {
                        id: pianoModeCheck
                        text: "Piano mode (Eb instead of D#, Bb instead of A#)"
                        checked: false
                  }

                  Label {
                        Layout.fillWidth: true
                        Layout.leftMargin: 20
                        wrapMode: Text.WordWrap
                        color: "#666666"
                        text: "Enharmonics always share a color, so Eb is drawn in the D# color "
                              + "and Bb in the A# color."
                  }

                  Label {
                        id: statusLabel
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: "#444444"
                        text: curScore ? "Ready." : "No score open - open a score first."
                  }

                  Item { Layout.fillHeight: true }

                  RowLayout {
                        Layout.alignment: Qt.AlignRight
                        spacing: 8

                        Button {
                              text: "Close"
                              onClicked: closePlugin()
                        }
                        Button {
                              id: runButton
                              text: "Run"
                              highlighted: true
                              onClicked: stylize(pianoModeCheck.checked)
                        }
                  }
            }
      }

      onRun: {}
}
