import { describe, expect, it } from 'vitest';
import { fifthsDelta, foldFifths, keyName, semitonesBetween, semitonesToC, stripTitleSuffix } from '../src/core/music';
import { findStaves, laneCount, paintRects, paintStrength, sectionColors, type Layout } from '../src/core/paint';
import { paintPdf } from '../src/core/pdf';
import { roundedPath } from '../src/core/pdf';
import { buildPartFile, newSong, partFingerprint, planPart, upgradeSong, withCollective } from '../src/core/song';
import { unpackMscz } from '../src/core/mscz';
import { applyHouseStyle } from '../src/core/style';
import { collectiveSubtitle, lyricistFor, parseKeyText, partFileName, titleCase } from '../src/core/texts';
import { buildPart, readScore, staffNames, tidyChordName } from '../src/core/transform';

// A two-measure score in the shape the engine writes after a MusicXML import:
// C major (so no key signature), a G chord symbol, G then D# tied over the bar.
const SCORE = `<?xml version="1.0" encoding="UTF-8"?>
<museScore version="4.00">
  <Score>
    <Part><Staff id="1"><StaffType group="pitched"><name>stdNormal</name></StaffType></Staff></Part>
    <Staff id="1">
      <VBox><height>12</height>
        <Text><style>title</style><offset x="0" y="-1"/><text><font size="22"/>Deu samba (C - Flauta)</text></Text>
        <Text><style>subtitle</style><text>Composição coletiva da Oficina de Choro do dia 15/07/2026</text></Text>
        <Text><style>poet</style><text>Maxixe (C)</text></Text>
      </VBox>
      <Measure><voice>
        <Clef><concertClefType>G</concertClefType></Clef>
        <TimeSig><sigN>2</sigN><sigD>4</sigD></TimeSig>
        <Harmony><root>15</root><name>07</name><base>13</base></Harmony>
        <Chord><durationType>quarter</durationType><StemDirection>up</StemDirection>
          <Note><pitch>67</pitch><tpc>15</tpc></Note></Chord>
        <Chord><durationType>quarter</durationType>
          <Note><Accidental><subtype>accidentalSharp</subtype></Accidental>
            <Spanner type="Tie"><Tie></Tie><next><location><measures>1</measures></location></next></Spanner>
            <pitch>63</pitch><tpc>23</tpc></Note></Chord>
        <LayoutBreak><subtype>line</subtype></LayoutBreak>
      </voice></Measure>
      <Measure><voice>
        <StaffText><text><font size="34"/><b>|</b></text></StaffText>
        <StaffText><text><font size="8"/><b>B</b></text></StaffText>
        <Chord><durationType>half</durationType>
          <Note><Spanner type="Tie"><prev><location><measures>-1</measures></location></prev></Spanner>
            <pitch>63</pitch><tpc>23</tpc></Note></Chord>
      </voice></Measure>
    </Staff>
  </Score>
</museScore>`;

const texts = { title: 'T', subtitle: '', composer: '', lyricist: 'Tom: C' };

describe('music', () => {
  it('transposes between the three instruments by the nearest interval', () => {
    expect(semitonesBetween('C', 'Bb')).toBe(2);
    expect(semitonesBetween('C', 'Eb')).toBe(-3);
    expect(semitonesBetween('Bb', 'C')).toBe(-2);
    expect(semitonesBetween('Bb', 'Eb')).toBe(-5);
    expect(semitonesBetween('Eb', 'C')).toBe(3);
    expect(semitonesBetween('Eb', 'Bb')).toBe(5);
  });
  it('moves the key signature with the notes', () => {
    // the table in the desktop README: a source in A major (3 sharps)
    expect(keyName(3 + fifthsDelta(2))).toBe('B');
    expect(keyName(3 + fifthsDelta(-3))).toBe('F#');
    expect(keyName(3 + fifthsDelta(-2))).toBe('G');
    expect(keyName(3 + fifthsDelta(-5))).toBe('E');
    expect(keyName(3 + fifthsDelta(3))).toBe('C');
    expect(keyName(3 + fifthsDelta(5))).toBe('D');
    expect(keyName(3, true)).toBe('F#m');
  });
  it('finds the shortest way to a signature without sharps or flats', () => {
    for (let fifths = -7; fifths <= 7; fifths++) {
      const by = semitonesToC(fifths);
      expect(foldFifths(fifths + fifthsDelta(by))).toBe(0);
      expect(Math.abs(by)).toBeLessThanOrEqual(6);
    }
    expect(semitonesToC(2)).toBe(-2); // D
    expect(semitonesToC(-3)).toBe(-3); // Eb
    expect(semitonesToC(5)).toBe(1); // B
  });
  it('strips the instrument from a title', () => {
    expect(stripTitleSuffix('Deu samba (Tom C)')).toBe('Deu samba');
    expect(stripTitleSuffix('Deu samba (Bb - Sax Tenor)')).toBe('Deu samba');
    expect(stripTitleSuffix('Deu samba (C) (C - Flauta)')).toBe('Deu samba');
  });
});

describe('texts', () => {
  it('keeps what a lyricist text says besides the key', () => {
    expect(parseKeyText('Tom: G')).toEqual({ keep: [], minor: false, dual: false });
    expect(parseKeyText('Maxixe (G)')).toEqual({ keep: ['Maxixe'], minor: false, dual: false });
    expect(parseKeyText('Tom: Em')).toEqual({ keep: [], minor: true, dual: false });
    expect(parseKeyText('Bolero (E/C#m)')).toEqual({ keep: ['Bolero'], minor: false, dual: true });
    expect(parseKeyText('Forma: AA BB A Coda\nTom: Bm/D')).toEqual({ keep: ['Forma: AA BB A Coda'], minor: true, dual: true });
  });
  it('writes the key line the way the score stated it', () => {
    expect(lyricistFor(['Maxixe'], -1, false, false)).toBe('Maxixe\nTom: F');
    expect(lyricistFor([], 0, true, true)).toBe('Tom: Am/C');
    expect(lyricistFor([], 2, false, true)).toBe('Tom: D/Bm');
  });
  it('keeps the date of a collective subtitle', () => {
    expect(collectiveSubtitle('Composição coletiva da Oficina de Choro do dia 15/07/2026')).toBe('Composição Coletiva 15/07/2026');
    expect(collectiveSubtitle('Composias coletra Oficina de Choro (I7/10/2025')).toBe('Composição Coletiva 7/10/2025');
    expect(collectiveSubtitle('')).toBe('Composição Coletiva');
  });
  it('names files like the library does', () => {
    expect(titleCase('do jeito que deu')).toBe('Do Jeito Que Deu');
    expect(titleCase('água de beber')).toBe('Água De Beber');
    expect(partFileName('Bb', 'deu samba', true)).toBe('(Bb) (Composição Coletiva) Deu Samba');
    expect(partFileName('C', 'Ache o Pato!', false)).toBe('(C) Ache O Pato!');
  });
});

describe('reading a score', () => {
  it('finds the texts, the key and the section marks', () => {
    const facts = readScore(SCORE);
    expect(facts.texts.title).toBe('Deu samba (C - Flauta)');
    expect(facts.texts.lyricist).toBe('Maxixe (C)');
    expect(facts.fifths).toBe(0);
    expect(facts.measures).toBe(2);
    expect(facts.marks).toEqual([{ measure: 2, letter: 'B' }]);
  });
});

describe('building a part', () => {
  const bb = buildPart(SCORE, { semitones: 2, piano: false, texts, marks: [{ measure: 1, letter: 'A' }] });
  const notes = bb.match(/<Note>[\s\S]*?<\/Note>/g)!;

  it('moves and respells every note', () => {
    expect(notes[0]).toContain('<pitch>69</pitch>');
    expect(notes[0]).toContain('<tpc>17</tpc>'); // A
    expect(notes[1]).toContain('<pitch>65</pitch>');
    expect(notes[1]).toContain('<tpc>13</tpc>'); // D# + 2 = F
    expect(bb).not.toContain('<Accidental>');
  });
  it('gives notes the big coloured pitch-name head, except tied-into ones', () => {
    expect(notes[0]).toContain('<small>1</small><headScheme>name-pitch</headScheme><color r="14" g="141" b="155" a="255"/>');
    expect(notes[1]).toContain('<headScheme>name-pitch</headScheme>'); // tied out of: still coloured
    expect(notes[2]).not.toContain('headScheme');
    expect(notes[2]).not.toContain('<color');
  });
  it('adds the key signature C major never wrote, and moves chord symbols', () => {
    expect(bb).toContain('<KeySig><accidental>2</accidental></KeySig><TimeSig>');
    expect(bb).toContain('<root>17</root><name>0</name><base>15</base>');
  });
  it('drops the source page layout', () => {
    expect(bb).not.toContain('LayoutBreak');
    expect(bb).not.toContain('StemDirection');
  });
  it('rewrites the frame texts and replaces old section marks with the wanted ones', () => {
    expect(bb).toContain('<VBox><height>10</height><Text><style>title</style><text>T</text></Text><Text><style>poet</style><text>Tom: C</text></Text></VBox>');
    expect(bb).not.toContain('StaffText');
    // the pin: two strokes of its line and the letter
    expect(bb.match(/<SystemText>/g)).toHaveLength(3);
    expect(bb).toContain('<color r="176" g="0" b="0" a="255"/>');
    expect(bb).toContain('<frameBgColor r="176" g="0" b="0" a="255"/>');
    expect(bb.indexOf('<SystemText>')).toBeLessThan(bb.indexOf('<Chord>'));
  });
  it('spells Eb and Bb in piano mode but keeps the D# colour', () => {
    const c = buildPart(SCORE, { semitones: 0, piano: true, texts, marks: [] });
    const dSharp = c.match(/<Note>[\s\S]*?<\/Note>/g)![1];
    expect(dSharp).toContain('<tpc>11</tpc>');
    expect(dSharp).toContain('<color r="60" g="162" b="65" a="255"/>');
    expect(c).not.toContain('<KeySig>');
  });
  it('folds a key signature past seven sharps, chords with it', () => {
    const sharp = SCORE.replace('<TimeSig>', '<KeySig><accidental>6</accidental></KeySig><TimeSig>');
    const up = buildPart(sharp, { semitones: 2, piano: false, texts, marks: [] });
    expect(up).toContain('<accidental>-4</accidental>'); // F# major + a tone = Ab major
    expect(up).toContain('<root>17</root>');
  });
  it('tidies the two chord names the engine imports oddly', () => {
    expect(tidyChordName('m7(b5)()')).toBe('m7(b5)');
    expect(tidyChordName('07')).toBe('0');
    expect(tidyChordName('7(b9)')).toBe('7(b9)');
  });
});

describe('a song', () => {
  const song = withCollective(newSong({ mscx: SCORE, mss: '<Style></Style>' }, 'deu-samba.mxl', 'id', 0), true);

  it('reads its defaults from the file', () => {
    expect(song.name).toBe('Deu Samba');
    expect(song.notes).toBe('Maxixe');
    expect(song.subtitle).toBe('Composição Coletiva 15/07/2026');
    expect(song.composer).toBe('Oficina de Choro');
    expect(song.marks).toEqual([{ measure: 2, letter: 'B' }]);
  });
  it('plans each part from the one source', () => {
    const eb = planPart({ ...song, sourceKey: 'Bb' }, 'Eb');
    expect(eb.semitones).toBe(-5);
    expect(eb.texts.title).toBe('Deu Samba (Eb - Sax Alto)');
    expect(eb.texts.lyricist).toBe('Maxixe\nTom: G');
    expect(eb.piano).toBe(false);
    expect(eb.fileName).toBe('(Eb) (Composição Coletiva) Deu Samba');
    expect(planPart(song, 'C').piano).toBe(true);
  });
});

describe('the score that is always in C', () => {
  const inD = SCORE.replace('<TimeSig>', '<KeySig><accidental>2</accidental></KeySig><TimeSig>');
  const song = newSong({ mscx: inD, mss: '' }, 'x.mxl', 'id', 0);

  it('moves a song in D down to C, whoever it was written for', () => {
    for (const sourceKey of ['C', 'Bb', 'Eb'] as const) {
      const plan = planPart({ ...song, sourceKey }, 'Tom C');
      expect([plan.semitones, plan.tom, plan.texts.title, plan.fileName]).toEqual([-2, 'Tom: C', 'Deu Samba (Tom C)', '(Tom C) Deu Samba']);
    }
    expect(planPart({ ...song, minor: true }, 'Tom C').tom).toBe('Tom: Am');
    expect(readScore(unpackMscz(buildPartFile(song, 'Tom C')).mscx).fifths).toBe(0);
  });
  it('is made for new songs, and added once to songs saved before it existed', () => {
    expect(song.targets).toEqual(['C', 'Bb', 'Eb', 'Tom C']);
    const old = upgradeSong({ ...song, version: undefined, targets: ['C', 'Eb'] });
    expect(old.targets).toEqual(['C', 'Eb', 'Tom C']);
    expect(upgradeSong({ ...old, targets: ['C'] }).targets).toEqual(['C']);
  });
});

describe('a staff set up for a transposing instrument', () => {
  it('keeps its written key when nothing is to be moved', () => {
    // sounding pitches a tone below what is printed, the key signature as printed
    const bb = SCORE.replace('<Staff id="1"><StaffType', '<Instrument><transposeChromatic>-2</transposeChromatic></Instrument><Staff id="1"><StaffType')
      .replace('<TimeSig>', '<KeySig><accidental>2</accidental></KeySig><TimeSig>');
    const made = buildPart(bb, { semitones: 0, piano: false, texts, marks: [] });
    expect(made).toContain('<pitch>69</pitch>');
    expect(readScore(made).fifths).toBe(2);
    expect(made).toContain('<root>15</root>');
    expect(readScore(bb).writtenFor).toBe('Bb');
    expect(newSong({ mscx: bb, mss: '' }, 'x.mxl', 'id', 0).sourceKey).toBe('Bb');
  });

  // Flute over tenor sax over alto sax, all three playing the same D E:
  // each is printed in its own key, and stored as it sounds.
  const line = (id: number, key: number, pitches: number[]) => `<Staff id="${id}"><Measure><voice>
    <KeySig><accidental>${key}</accidental></KeySig><TimeSig><sigN>2</sigN><sigD>4</sigD></TimeSig>
    ${pitches.map((p) => `<Chord><durationType>quarter</durationType><Note><pitch>${p}</pitch><tpc>16</tpc><tpc2>18</tpc2></Note></Chord>`).join('')}
    </voice></Measure></Staff>`;
  const player = (id: number, chromatic: number) => `<Part><Staff id="${id}"><StaffType group="pitched"/></Staff>
    <Instrument>${chromatic ? `<transposeChromatic>${chromatic}</transposeChromatic>` : ''}</Instrument></Part>`;
  const mixed = (order: number[]) => {
    const all = [{ chromatic: 0, key: 2, pitches: [74, 76] }, { chromatic: -14, key: 4, pitches: [62, 64] }, { chromatic: -9, key: 5, pitches: [62, 64] }];
    const lines = order.map((i) => all[i]);
    return `<museScore version="4.00"><Score>${lines.map((l, i) => player(i + 1, l.chromatic)).join('')}
      ${lines.map((l, i) => line(i + 1, l.key, l.pitches)).join('')}</Score></museScore>`;
  };
  const read = (made: string) => (made.match(/<Staff id="\d+"><(?:VBox|Measure)[\s\S]*?<\/Staff>/g) || []).map((staff) => ({
    key: Number(/<accidental>(-?\d+)</.exec(staff)![1]),
    pitches: [...staff.matchAll(/<pitch>(\d+)</g)].map((p) => Number(p[1])),
  }));

  it('brings every line of a mixed score to read like the top one', () => {
    const made = buildPart(mixed([0, 1, 2]), { semitones: 0, piano: false, texts, marks: [] });
    expect(read(made)).toEqual([0, 1, 2].map(() => ({ key: 2, pitches: [74, 76] })));
    expect(made).not.toContain('transposeChromatic');
    // a tone up for a Bb instrument: all three lines in E
    expect(read(buildPart(mixed([0, 1, 2]), { semitones: 2, piano: false, texts, marks: [] })))
      .toEqual([0, 1, 2].map(() => ({ key: 4, pitches: [76, 78] })));
  });
  it('counts from the top line as it is printed, whatever instrument that is', () => {
    // tenor sax on top: its E F# is what the song is "written for Bb" as
    const song = newSong({ mscx: mixed([1, 0, 2]), mss: '' }, 'x.mxl', 'id', 0);
    expect([song.sourceKey, song.fifths]).toEqual(['Bb', 4]);
    expect(read(unpackMscz(buildPartFile(song, 'Bb')).mscx)).toEqual([0, 1, 2].map(() => ({ key: 4, pitches: [76, 78] })));
    expect(read(unpackMscz(buildPartFile(song, 'C')).mscx)).toEqual([0, 1, 2].map(() => ({ key: 2, pitches: [74, 76] })));
    expect(read(unpackMscz(buildPartFile(song, 'Tom C')).mscx)).toEqual([0, 1, 2].map(() => ({ key: 0, pitches: [72, 74] })));
  });
});

describe('a section mark', () => {
  it('is read back from a part that carries the pin', () => {
    const made = buildPart(SCORE, { semitones: 0, piano: false, texts, marks: [{ measure: 1, letter: 'C' }] });
    expect(readScore(made).marks).toEqual([{ measure: 1, letter: 'C' }]);
  });
});

describe('paint', () => {
  // Two systems of a score with two lines: bars 1 to 3, then bars 4 and 5.
  const line = (y: number) => `<polyline class="StaffLines" fill="none" points="100,${y} 700,${y}"/>`;
  const staff = (top: number) => [0, 10, 20, 30, 40].map((d) => line(top + d)).join('');
  const page = `<svg>${staff(100)}${staff(200)}${staff(400)}${staff(500)}</svg>`;
  const bar = (measure: number, x: number, y: number) => ({ measure, page: 0, x, y, width: 200, height: 140 });
  const layout: Layout = {
    measures: [bar(1, 100, 100), bar(2, 300, 100), bar(3, 500, 100), bar(4, 100, 400), bar(5, 300, 400)],
    staves: findStaves([page]),
  };
  const marks = [{ measure: 1, letter: 'A' }, { measure: 3, letter: 'B' }];

  it('finds the staves in a page drawing', () => {
    expect(layout.staves).toEqual([
      { page: 0, x: 100, y: 100, width: 600, height: 40 }, { page: 0, x: 100, y: 200, width: 600, height: 40 },
      { page: 0, x: 100, y: 400, width: 600, height: 40 }, { page: 0, x: 100, y: 500, width: 600, height: 40 },
    ]);
    expect(laneCount(layout)).toBe(2);
    expect(laneCount({ measures: layout.measures, staves: [] })).toBe(1);
  });
  it('gives every measure the colour of its section', () => {
    const colors = sectionColors([{ measure: 2, letter: 'A' }, { measure: 4, letter: 'B' }], 5);
    expect([1, 2, 3, 4, 5].map((m) => colors.get(m))).toEqual([undefined, '#b00000', '#b00000', '#0055ff', '#0055ff']);
  });
  it('shows as much colour as the song says, else as chosen last, else 7 %, within limits', () => {
    expect(paintStrength(undefined)).toBe(0.07);
    expect(paintStrength({})).toBe(0.07);
    expect(paintStrength({}, 0.2)).toBe(0.2);
    expect(paintStrength({ strength: 0.31 }, 0.2)).toBe(0.31);
    expect(paintStrength({ strength: 0.123 })).toBe(0.12);
    expect(paintStrength({ strength: 0 })).toBe(0.02);
    expect(paintStrength({ strength: 3 })).toBe(0.5);
    expect(paintStrength({ strength: NaN })).toBe(0.07);
  });
  it('draws the paint into a PDF at the strength asked for', async () => {
    const { PDFDocument, PDFName, PDFDict, PDFNumber } = await import('pdf-lib');
    const blank = await PDFDocument.create();
    blank.addPage([612, 792]);
    const rect = { page: 0, x: 100, y: 100, width: 400, height: 200, radius: 10, color: '#00963c' };
    const opacities = async (strength: number) => {
      const painted = await PDFDocument.load(await paintPdf(await blank.save(), [rect], 3060, strength));
      const states = painted.getPage(0).node.Resources()!.lookup(PDFName.of('ExtGState'), PDFDict);
      return states.entries().map(([, ref]) => (painted.context.lookup(ref, PDFDict).lookup(PDFName.of('ca'), PDFNumber)).asNumber());
    };
    expect(await opacities(0.07)).toEqual([0.07]);
    expect(await opacities(0.35)).toEqual([0.35]);
  });
  it('keeps the speed of the player with the song, within its limits', async () => {
    const { playSpeed, playSpeedOf, playChordsOf } = await import('../src/core/song');
    const song = newSong({ mscx: SCORE, mss: '' }, 'x.mxl', 'id', 0);
    expect(playSpeedOf(song)).toBe(1);
    expect(playChordsOf(song)).toBe(true);
    const slow = { ...song, player: { speed: 0.65, chords: false } };
    expect(playSpeedOf(slow)).toBe(0.65);
    expect(playChordsOf(slow)).toBe(false);
    expect(playSpeed(0.1)).toBe(0.4);
    expect(playSpeed(9)).toBe(1.5);
    expect(playSpeed(0.7049)).toBe(0.7);
    expect(playSpeed(NaN)).toBe(1);
    // it changes how the song is heard, not how it is printed: no part is made again
    expect(partFingerprint(slow, 'C')).toBe(partFingerprint(song, 'C'));
  });
  it('paints nothing unless asked', () => {
    expect(paintRects(layout, undefined, marks, 'C')).toEqual([]);
    expect(paintRects(layout, { sections: false, bars: {} }, marks, 'C')).toEqual([]);
  });
  it('paints a section as one stretch per system, over all its lines', () => {
    const rects = paintRects(layout, { sections: true }, marks, 'C');
    expect(rects.map((r) => [r.x, r.width, r.color])).toEqual([[100, 400, '#b00000'], [500, 200, '#0055ff'], [100, 400, '#0055ff']]);
    // 1.15 staff heights above, 0.55 of one below, the first system being free on top
    expect(rects[0].y).toBeCloseTo(54);
    expect(rects[0].y + rects[0].height).toBeCloseTo(262);
  });
  it('lets a bar painted by hand win over its section', () => {
    const rects = paintRects(layout, { sections: true, bars: { 2: '#00963c' } }, marks, 'C');
    expect(rects.slice(0, 3).map((r) => [r.x, r.width, r.color])).toEqual([[100, 200, '#b00000'], [300, 200, '#00963c'], [500, 200, '#0055ff']]);
    expect(paintRects(layout, { bars: { 5: '#00963c' } }, [], 'C').map((r) => [r.x, r.y, r.color])).toEqual([[300, 354, '#00963c']]);
  });
  it('paints a line in the part it was chosen for, and stops the bar tints there', () => {
    const paint = { sections: true, lanes: { Bb: { 1: '#e6b400' } } };
    expect(paintRects(layout, paint, marks, 'C').some((r) => r.color === '#e6b400')).toBe(false);
    const rects = paintRects(layout, paint, marks, 'Bb');
    const lanes = rects.filter((r) => r.color === '#e6b400');
    expect(lanes.map((r) => [r.x, r.y, r.width, r.height].map(Math.round))).toEqual([[100, 182, 600, 76], [100, 482, 400, 76]]);
    const others = rects.filter((r) => r.color !== '#e6b400' && r.y < 300);
    for (const r of others) expect(r.y + r.height <= 182.01 || r.y >= 257.99).toBe(true);
    expect(paintRects(layout, { lanes: { Bb: { 5: '#e6b400' } } }, marks, 'Bb')).toEqual([]);
  });
  it('paints several lines, each in its own colour, without overlap', () => {
    const rects = paintRects(layout, { sections: true, lanes: { C: { 0: '#d92b2b', 1: '#e6b400' } } }, marks, 'C').filter((r) => r.y < 300);
    const [first, second] = ['#d92b2b', '#e6b400'].map((color) => rects.find((r) => r.color === color)!);
    expect(first.y + first.height).toBeLessThanOrEqual(second.y);
    for (const bar of rects.filter((r) => r !== first && r !== second)) {
      for (const line of [first, second]) expect(bar.y + bar.height <= line.y + 0.01 || bar.y >= line.y + line.height - 0.01).toBe(true);
    }
  });
  it('draws a rounded rectangle no rounder than it is wide', () => {
    expect(roundedPath(100, 40, 10)).toBe('M 10 0 H 90 A 10 10 0 0 1 100 10 V 30 A 10 10 0 0 1 90 40 H 10 A 10 10 0 0 1 0 30 V 10 A 10 10 0 0 1 10 0 Z');
    expect(roundedPath(10, 40, 10)).toContain('A 5 5 ');
  });
  it('does not make the parts be rendered again', () => {
    const song = newSong({ mscx: SCORE, mss: '' }, 'x.mxl', 'id', 0);
    expect(partFingerprint({ ...song, paint: { sections: true } }, 'C')).toBe(partFingerprint(song, 'C'));
  });
  it('names the lines of a score', () => {
    expect(staffNames('<Part id="1"><Staff id="1"></Staff><trackName>Solo 1</trackName><Instrument><longName>Flauta</longName></Instrument></Part><Part id="2"><Staff id="2"></Staff><Staff id="3"></Staff><trackName>Piano</trackName></Part>'))
      .toEqual(['Flauta', 'Piano', 'Piano']);
  });
});

describe('staff space', () => {
  const song = newSong({ mscx: SCORE, mss: '<museScore><Style>\n<Spatium>1.75</Spatium>\n  </Style></museScore>' }, 'x.mxl', 'id', 0);
  const spatium = (s: typeof song) => unpackMscz(buildPartFile(s, 'C')).mss.match(/<Spatium>([^<]*)</)![1];

  it('is the house 0.067 in unless the song says otherwise', () => {
    expect(spatium(song)).toBe('1.7018');
    expect(spatium({ ...song, staffSpace: 0.06 })).toBe('1.5240');
  });
  it('makes the parts be rendered again when it changes', () => {
    expect(partFingerprint({ ...song, staffSpace: 0.06 }, 'C')).not.toBe(partFingerprint(song, 'C'));
    expect(partFingerprint({ ...song, staffSpace: 0.067 }, 'C')).toBe(partFingerprint(song, 'C'));
  });
});

describe('house style', () => {
  it('replaces known values and adds missing ones', () => {
    const styled = applyHouseStyle('<museScore><Style>\n<smallNoteMag>0.7</smallNoteMag>\n  </Style></museScore>');
    expect(styled).toContain('<smallNoteMag>2</smallNoteMag>');
    expect(styled).toContain('<stemWidth>0.2</stemWidth>');
    expect(styled.match(/<smallNoteMag>/g)).toHaveLength(1);
  });
});
