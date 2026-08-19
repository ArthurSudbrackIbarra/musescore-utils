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

SESSION_JSON = pathlib.Path(
    os.path.expandvars(r"%LOCALAPPDATA%\MuseScore\MuseScore4\session\session.json")
)
RECENT_JSON = pathlib.Path(
    os.path.expandvars(r"%LOCALAPPDATA%\MuseScore\MuseScore4\recent_files.json")
)

# Frame text kinds we manage, and the <style> they carry in the .mscx.
FRAME_STYLES = {"title": "title", "subtitle": "subtitle", "composer": "composer", "lyricist": "poet"}


@dataclass
class ScoreInfo:
    path: pathlib.Path
    title: str = ""
    subtitle: str = ""
    composer: str = ""
    lyricist: str = ""
    fifths: int = 0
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
        for block in re.findall(r"<Text>.*?</Text>", vbox.group(0), re.S):
            style = re.search(r"<style>(\w+)</style>", block)
            body = re.search(r"<text>(.*?)</text>", block, re.S)
            if not style:
                continue
            for kind, mscx_style in FRAME_STYLES.items():
                if style.group(1) == mscx_style:
                    info.present.add(kind)
                    info.counts[kind] = info.counts.get(kind, 0) + 1
                    setattr(info, kind, _strip_markup(body.group(1) if body else ""))

    key = re.search(r"<KeySig>.*?<concertKey>(-?\d+)</concertKey>", xml, re.S)
    if key:
        info.fifths = int(key.group(1))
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


def _norm(name: str) -> str:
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
        target = _norm(wanted)
        for child in sorted(parent.iterdir()):
            if child.is_dir() and _norm(child.name) == target:
                return child
    return parent / wanted


def score_name(song: str, prefix: str = "") -> str:
    """Folder / file base name, e.g. "(Composição Coletiva) Deu Samba"."""
    return prefix + title_case(song)
