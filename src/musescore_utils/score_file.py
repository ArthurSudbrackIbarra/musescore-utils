"""Reading facts out of .mscz files, and working out where output goes.

MuseScore has no scripting hook for "what is open and what does it contain", but
it does keep the answer on disk: ``session.json`` lists the open scores and an
.mscz is a zip around a plain-XML .mscx.  Reading those beats guessing from
pixels for everything except *where* an element sits on screen.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field

# Where the parts are filed, by key and then by score.
DEFAULT_BASE_DIR = pathlib.Path(
    r"C:\Users\hipop\OneDrive\Documentos\Partituras\Oficina de Choro"
)

SESSION_JSON = pathlib.Path(
    os.path.expandvars(r"%LOCALAPPDATA%\MuseScore\MuseScore4\session\session.json")
)
RECENT_JSON = pathlib.Path(
    os.path.expandvars(r"%LOCALAPPDATA%\MuseScore\MuseScore4\recent_files.json")
)

# Frame text kinds we manage, and the <style> names they carry in the .mscx.
# MuseScore 4 writes them lowercase, MuseScore 3 capitalised ("Title"), and the
# lyricist has always been stored as the "poet" style.
FRAME_STYLES = {
    "title": ("title",),
    "subtitle": ("subtitle",),
    "composer": ("composer",),
    "lyricist": ("poet", "lyricist"),
}

# A date anywhere in a text: "20/04/2026", "15-7-26", "1.5.2026".
DATE_RE = re.compile(r"(?<![0-9])\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{2,4}(?![0-9])")
# A lyricist line that states the key, e.g. "Tom: A" or "Tom - F#m".
KEY_LINE_RE = re.compile(r"^\s*tom\s*[:\-]", re.I)
# One key, or the relative pair they often write: "Bm", "F#", "Bm/D", "E/C#m".
# Not case-insensitive on purpose - the note letter is always upper case, and
# folding case would match ordinary words.
_KEY = r"[A-G][#b]?(?:m|min|menor)?"
KEYS_RE = re.compile(rf"({_KEY})(\s*/\s*({_KEY}))?")
# The older convention, style and key on one line: "Samba-Choro (E)",
# "Choro-maracatu (Em/G)_".
KEY_IN_PARENS_RE = re.compile(rf"\(\s*({_KEY})(\s*/\s*({_KEY}))?\s*\)[\s_]*$")
MINOR_SUFFIX_RE = re.compile(r"(?:m|min|menor)$")
# Our own file and folder names: "(Composição Coletiva) Deu Samba", and the
# "(Bb) " a part name starts with.
COLLECTIVE_IN_NAME_RE = re.compile(r"\(\s*composicao\s+coletiva\s*\)")
KEY_MARKER_RE = re.compile(r"^\s*\((?:C|Bb|Eb)\)\s*", re.I)
NAME_PREFIX_RE = re.compile(
    r"^\s*\((?:C|Bb|Eb)\)\s*|^\s*\(\s*composi[cç][aã]o\s+coletiva\s*\)\s*", re.I
)


@dataclass
class ScoreInfo:
    path: pathlib.Path
    title: str = ""
    subtitle: str = ""
    composer: str = ""
    lyricist: str = ""
    #: key signature of the first staff, as the part is *written*
    fifths: int = 0
    #: how far the written key sits from the concert key, in fifths.  Not zero
    #: when the staff's instrument transposes - a B flat clarinet part is
    #: written two fifths above concert pitch - which is exactly the case where
    #: MuseScore's Transpose dialog and the score disagree about "the key".
    staff_fifths: int = 0
    present: set[str] = field(default_factory=set)  # which of FRAME_STYLES exist
    counts: dict[str, int] = field(default_factory=dict)  # how many of each


def _mscx_of(path: pathlib.Path) -> str:
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".mscx")]
        if not names:
            raise ValueError(f"{path} contains no .mscx")
        # An .mscz with excerpts holds several; the main score is the shallowest.
        names.sort(key=lambda n: (n.count("/"), len(n)))
        return z.read(names[0]).decode("utf-8", "replace")


def _strip_markup(text: str) -> str:
    """MuseScore stores rich text: '<font size="8"/>Samba' -> 'Samba'."""
    text = re.sub(r"<[^>]+>", "", text)
    return (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .strip()
    )


def read_score(path: pathlib.Path) -> ScoreInfo:
    xml = _mscx_of(path)
    info = ScoreInfo(path=path)

    vbox = re.search(r"<VBox>.*?</VBox>", xml, re.S)
    if vbox:
        blocks = re.findall(r"<Text>.*?</Text>", vbox.group(0), re.S)
        for block in blocks:
            style = re.search(r"<style>(\w+)</style>", block)
            body = re.search(r"<text>(.*?)</text>", block, re.S)
            if not style:
                continue
            for kind, mscx_styles in FRAME_STYLES.items():
                if style.group(1).lower() in mscx_styles:
                    info.present.add(kind)
                    info.counts[kind] = info.counts.get(kind, 0) + 1
                    setattr(info, kind, _strip_markup(body.group(1) if body else ""))
        if "lyricist" not in info.present:
            # Some scores keep the style and the key in a plain frame text
            # instead of the lyricist one.  It sits in the same place and holds
            # the same thing, so it stands in for the lyricist - and must, or
            # editing "the lyricist" would land on it and wipe what it says.
            for block in blocks:
                style = re.search(r"<style>frame</style>", block, re.I)
                if not style:
                    continue
                body = re.search(r"<text>(.*?)</text>", block, re.S)
                info.lyricist = _strip_markup(body.group(1) if body else "")
                info.present.add("lyricist")
                info.counts["lyricist"] = 1
                break

    # The key signature of the first staff.  MuseScore 4 stores the concert key,
    # and <actualKey> as well when the staff's instrument transposes - that one
    # is the key the part is *written* in, which is the one that belongs in the
    # "Tom:" text.  MuseScore 3 stored the same number as <accidental>.
    block = re.search(r"<KeySig>.*?</KeySig>", xml, re.S)
    if block:
        def key_tag(name: str) -> int | None:
            found = re.search(rf"<{name}>(-?\d+)</{name}>", block.group(0))
            return int(found.group(1)) if found else None

        concert = key_tag("concertKey")
        if concert is None:
            concert = key_tag("accidental")
        written = key_tag("actualKey")
        if written is None:
            written = concert
        if written is not None:
            info.fifths = written
            info.staff_fifths = written - (concert if concert is not None else written)
    return info


def open_scores() -> list[pathlib.Path]:
    """Scores MuseScore currently has open, most useful first."""
    for source in (SESSION_JSON, RECENT_JSON):
        if not source.exists():
            continue
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        paths = [pathlib.Path(p) for p in data if isinstance(p, str)]
        paths = [p for p in paths if p.exists()]
        if paths:
            return paths
    return []


def active_score(window_title: str) -> pathlib.Path | None:
    """Pick the open score whose file name matches MuseScore's window title.

    MuseScore titles its window after the active tab (with a leading "*" when
    there are unsaved changes), which is how we tell tabs apart.
    """
    stem = window_title.lstrip("*").strip()
    if stem in ("MuseScore Studio", ""):
        return None  # the start centre: no score is open
    candidates = open_scores()
    for path in candidates:
        if path.stem == stem:
            return path
    return candidates[0] if candidates else None


# --- naming ----------------------------------------------------------------
def title_case(name: str) -> str:
    """Their folder convention: every word capitalised, accents preserved."""
    return re.sub(
        r"(^|[\s\-(/'])([^\W\d_])",
        lambda m: m.group(1) + m.group(2).upper(),
        name,
        flags=re.UNICODE,
    )


def fold_name(name: str) -> str:
    """Fold case, accents and repeated spaces, for matching existing folders."""
    flat = unicodedata.normalize("NFKD", name)
    flat = "".join(c for c in flat if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", flat).strip().casefold()


def resolve_folder(parent: pathlib.Path, wanted: str) -> pathlib.Path:
    """Reuse an existing score folder if one matches loosely, else use ``wanted``.

    Their library has folders like "(Composição Coletiva)  Insatisfeita" with a
    double space; matching loosely avoids creating a near-duplicate next to it.
    """
    if parent.is_dir():
        target = fold_name(wanted)
        for child in sorted(parent.iterdir()):
            if child.is_dir() and fold_name(child.name) == target:
                return child
    return parent / wanted


def score_name(song: str, prefix: str = "") -> str:
    """Folder / file base name, e.g. "(Composição Coletiva) Deu Samba"."""
    return prefix + title_case(song)


def find_date(text: str) -> str:
    """The first date in a text, verbatim ("... do dia 15/07/2026" -> "15/07/2026")."""
    found = DATE_RE.search(text or "")
    return found.group(0).strip() if found else ""


@dataclass(frozen=True)
class KeyText:
    """What a score's lyricist frame says, split into what to keep and the key.

    Two conventions are in use in their library: a "Tom: G" line of its own
    (newer) and the style with the key after it, "Samba-Choro (E)" (older).
    Either way the key is ours to rewrite and everything else - the style of the
    piece, a "Forma: AA BB A" line - has to survive.  Where they name the
    relative pair ("Tom: Bm/D", "Bolero (E/C#m)") that shape is worth keeping
    too, and since transposing changes neither the mode nor the shape, both are
    read once here and applied to every version.
    """

    #: lines to keep above the key, with any key statement taken out of them
    keep: list[str]
    #: whether the key they gave was minor (None when they gave none at all)
    minor: bool | None
    #: whether they gave the relative major *and* minor
    dual: bool


def parse_key_text(text: str) -> KeyText:
    keep: list[str] = []
    minor: bool | None = None
    dual = False
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if KEY_LINE_RE.match(line):
            keys = KEYS_RE.search(line)  # a key statement: drop the whole line
        else:
            keys = KEY_IN_PARENS_RE.search(line)
            if keys is not None:
                line = line[: keys.start()].strip()
            if line:
                keep.append(line)
        if keys is not None and minor is None:
            minor = bool(MINOR_SUFFIX_RE.search(keys.group(1)))
            dual = bool(keys.group(2))
    return KeyText(keep=keep, minor=minor, dual=dual)


def named_collective(*names: str) -> bool:
    """Is any of these names one of our "(Composição Coletiva) ..." names?

    Lets a score already filed as a collective one keep that name when another
    key is generated from it, without having to say so on the command line.
    """
    return any(COLLECTIVE_IN_NAME_RE.search(fold_name(name)) for name in names if name)


def part_base_name(stem: str) -> str:
    """The library name behind a part file, or "" when it is not one of ours.

    "(Bb) (Composicao Coletiva) Deu Samba" -> "(Composicao Coletiva) Deu Samba".
    Titles drift from the names things are filed under ("Ache o Pato!" against
    the folder "Ache O Pato"), so a score that already lives in the library keeps
    the name it has there - deriving a new one from its title would file the next
    key in a second folder beside the first.
    """
    if not KEY_MARKER_RE.match(stem):
        return ""
    return KEY_MARKER_RE.sub("", stem, count=1).strip()


def strip_name_prefixes(name: str) -> str:
    """"(Bb) (Composição Coletiva) Deu Samba" -> "Deu Samba"."""
    out = name
    while True:
        stripped = NAME_PREFIX_RE.sub("", out, count=1)
        if stripped == out:
            return out.strip()
        out = stripped
