"""Instrument keys, transposition intervals and key-signature names."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .layout import INTERVAL_INDEX


@dataclass(frozen=True)
class Instrument:
    key: str  # "C" | "Bb" | "Eb"
    offset: int  # semitones the WRITTEN note sits above concert pitch
    label: str  # goes in the score title, e.g. "Bb - Sax Tenor"
    folder: str  # sub-folder of the output directory


INSTRUMENTS: dict[str, Instrument] = {
    "C": Instrument("C", 0, "C - Flauta", "Dó"),
    "Bb": Instrument("Bb", 2, "Bb - Sax Tenor", "Si Bemol"),
    "Eb": Instrument("Eb", 9, "Eb - Sax Alto", "Mi Bemol"),
}

KEYS = tuple(INSTRUMENTS)  # ("C", "Bb", "Eb")

# Semitones -> the interval MuseScore's "By interval" dropdown calls it.  Only
# the intervals that can come up between C/Bb/Eb parts are listed.
_SEMITONE_INTERVAL = {
    1: "Minor second",
    2: "Major second",
    3: "Minor third",
    4: "Major third",
    5: "Perfect fourth",
    6: "Augmented fourth",
    7: "Perfect fifth",
    8: "Minor sixth",
    9: "Major sixth",
    10: "Minor seventh",
    11: "Major seventh",
    12: "Perfect octave",
}

# Key signature (number of fifths, -7..7) -> key name.
MAJOR_BY_FIFTHS = {
    -7: "Cb", -6: "Gb", -5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F",
    0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", 7: "C#",
}
MINOR_BY_FIFTHS = {
    -7: "Ab", -6: "Eb", -5: "Bb", -4: "F", -3: "C", -2: "G", -1: "D",
    0: "A", 1: "E", 2: "B", 3: "F#", 4: "C#", 5: "G#", 6: "D#", 7: "A#",
}
_FIFTHS_BY_MAJOR = {v: k for k, v in MAJOR_BY_FIFTHS.items()}
_FIFTHS_BY_MINOR = {v: k for k, v in MINOR_BY_FIFTHS.items()}


@dataclass(frozen=True)
class Transposition:
    """One chromatic transposition, as the Transpose dialog needs it."""

    semitones: int
    interval: str  # dropdown label, e.g. "Major second"
    direction: str  # "up" | "down"

    @property
    def interval_index(self) -> int:
        return INTERVAL_INDEX[self.interval]

    @property
    def fifths_delta(self) -> int:
        """How the key signature moves, in fifths (sharps positive)."""
        return ((7 * self.semitones + 6) % 12) - 6

    def __str__(self) -> str:
        return f"{self.interval} {self.direction} ({self.semitones:+d} semitones)"


def nearest_octave(semitones: int) -> int:
    """Fold an interval into the -5..+6 window, i.e. the closest octave."""
    m = ((semitones % 12) + 12) % 12
    return m - 12 if m > 6 else m


def transposition_between(from_key: str, to_key: str) -> Transposition | None:
    """What to feed the Transpose dialog to turn a ``from_key`` part into a
    ``to_key`` one, keeping the sounding pitch.  None when nothing to do."""
    raw = INSTRUMENTS[to_key].offset - INSTRUMENTS[from_key].offset
    semis = nearest_octave(raw)
    if semis == 0:
        return None
    return Transposition(semis, _SEMITONE_INTERVAL[abs(semis)], "up" if semis > 0 else "down")


def parse_key_name(name: str) -> tuple[int, bool]:
    """"F#m" -> (3, True), "Bb" -> (-2, False).  Returns (fifths, is_minor)."""
    text = name.strip().replace("♯", "#").replace("♭", "b")
    m = re.fullmatch(r"([A-Ga-g])([#b]?)\s*(m|min|minor)?", text)
    if not m:
        raise ValueError(f"cannot read key name {name!r} (expected e.g. A, Bb, F#m)")
    root = m.group(1).upper() + m.group(2)
    minor = bool(m.group(3))
    table = _FIFTHS_BY_MINOR if minor else _FIFTHS_BY_MAJOR
    if root not in table:
        raise ValueError(f"{name!r} is not a key MuseScore can write with one accidental")
    return table[root], minor


def key_name(fifths: int, minor: bool = False) -> str:
    """(3, True) -> "F#m".  Enharmonically folds keys beyond 7 accidentals."""
    while fifths > 7:
        fifths -= 12
    while fifths < -7:
        fifths += 12
    return MINOR_BY_FIFTHS[fifths] + "m" if minor else MAJOR_BY_FIFTHS[fifths]


def transpose_key_name(name: str, transposition: Transposition | None) -> str:
    """Move a written key name by a transposition, keeping major/minor."""
    if transposition is None:
        return name
    fifths, minor = parse_key_name(name)
    return key_name(fifths + transposition.fifths_delta, minor)


def title_suffix(key: str) -> str:
    return f"({INSTRUMENTS[key].label})"


def strip_title_suffix(title: str) -> str:
    """"Deu samba (Bb - Sax Tenor)" -> "Deu samba"."""
    labels = "|".join(re.escape(i.label) for i in INSTRUMENTS.values())
    # Also drop a bare "(C)" / "(Bb)" / "(Eb)" tail, and tolerate stray spaces.
    pattern = rf"\s*\(\s*(?:{labels}|C|Bb|Eb)\s*\)\s*$"
    out = title
    while True:
        stripped = re.sub(pattern, "", out, flags=re.I)
        if stripped == out:
            return out.strip()
        out = stripped
