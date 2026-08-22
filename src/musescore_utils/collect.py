"""collect-parts: gather the parts made in the last while, ready to upload.

make-parts files what it produces by key and by score, which is where those
files belong but a poor place to answer "what did I just make?".  This walks the
library for .mscz and .pdf files touched inside a time window and copies them
into one fresh folder holding a C, Bb and Eb sub-folder - each of them flat, so
a whole key can be selected at once and dropped into Drive.

Only the modification time is looked at.  A file that was just created has a
fresh one too, while the *creation* time Windows reports says when this machine
got the file, which OneDrive resets on every re-download - old scores would look
new.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta

from .music import INSTRUMENTS, KEYS
from .score_file import DEFAULT_BASE_DIR, fold_name

DEFAULT_OUT_DIR = pathlib.Path(os.path.expanduser("~")) / "Documents" / "musescore-utils uploads"
SUFFIXES = (".mscz", ".pdf")
#: files that belong to no key - a score kept outside the library's key folders
OTHER_DIR = "Outros"

# "(Bb) Deu Samba.pdf" -> Bb.  What make-parts names its output.
NAME_KEY_RE = re.compile(r"^\s*\(\s*(C|Bb|Eb)\s*\)", re.I)
KEY_BY_NAME = {key.casefold(): key for key in KEYS}
# "Si Bemol" -> Bb.  How the library is filed.
KEY_BY_FOLDER = {fold_name(inst.folder): key for key, inst in INSTRUMENTS.items()}

# A window as they would say it: "1h", "90m", "1h30m", "2d", "1w".
STEP_RE = re.compile(r"(\d+)\s*([smhdw])", re.I)
SPAN_RE = re.compile(r"(?:\s*\d+\s*[smhdw]\s*)+", re.I)
UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days", "w": "weeks"}
STAMP_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S",
                 "%Y-%m-%dT%H:%M", "%Y-%m-%d", "%H:%M")


@dataclass
class Found:
    path: pathlib.Path
    key: str  # "C" | "Bb" | "Eb" | OTHER_DIR
    changed: datetime


def parse_window(text: str, now: datetime | None = None) -> tuple[datetime, str]:
    """Turn "1h" / "90m" / "today" / "2026-08-21 09:00" into a cutoff time.

    Returns the cutoff and a label for it, so the folder can be named after what
    was asked for and not only after the moment it was made.
    """
    now = now or datetime.now()
    text = (text or "").strip()
    if not text:
        raise ValueError("no time window given")

    low = text.casefold()
    if low in ("today", "hoje"):
        return now.replace(hour=0, minute=0, second=0, microsecond=0), "today"
    if low in ("yesterday", "ontem"):
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return midnight - timedelta(days=1), "since yesterday"
    if low in ("all", "todos", "everything"):
        return datetime.min, "all time"

    if low.startswith("last "):
        low = low[5:].strip()
    if re.fullmatch(r"\d+", low):  # a bare number means hours
        low += "h"
    if SPAN_RE.fullmatch(low):
        steps = STEP_RE.findall(low)
        span = timedelta(**{UNITS[unit.lower()]: int(amount) for amount, unit in steps})
        if not span:
            raise ValueError(f"{text!r} is a window of no length")
        return now - span, "last " + " ".join(a + u.lower() for a, u in steps)

    for fmt in STAMP_FORMATS:
        try:
            stamp = datetime.strptime(text, fmt)
        except ValueError:
            continue
        if fmt == "%H:%M":  # a time of day means today at that time
            stamp = now.replace(hour=stamp.hour, minute=stamp.minute,
                                second=0, microsecond=0)
        return stamp, "since " + stamp.strftime("%Y-%m-%d %H-%M")

    raise ValueError(
        f"{text!r} is not a time window - try 1h, 90m, 2d, 1w, 1h30m, today, "
        "or a moment like '2026-08-21 09:00'"
    )


def key_of(path: pathlib.Path) -> str:
    """Which part a file belongs to: its name says so, else its folder does."""
    named = NAME_KEY_RE.match(path.stem)
    if named:
        return KEY_BY_NAME[named.group(1).casefold()]
    for part in reversed(path.parts):
        key = KEY_BY_FOLDER.get(fold_name(part))
        if key:
            return key
    return OTHER_DIR


def find_recent(root: pathlib.Path, cutoff: datetime,
                skip: pathlib.Path | None = None) -> list[Found]:
    """Every .mscz / .pdf under ``root`` modified at or after ``cutoff``."""
    stamp = float("-inf") if cutoff == datetime.min else cutoff.timestamp()
    out: list[Found] = []
    for path in root.rglob("*"):
        if path.suffix.lower() not in SUFFIXES or not path.is_file():
            continue
        if any(part.startswith(".") for part in path.parts):  # .mscbackup and friends
            continue
        if skip is not None and skip in path.parents:  # an earlier collection
            continue
        try:
            changed = path.stat().st_mtime
        except OSError:
            continue
        if changed >= stamp:
            out.append(Found(path=path, key=key_of(path),
                             changed=datetime.fromtimestamp(changed)))
    return sorted(out, key=lambda f: (f.key, fold_name(f.path.stem), f.path.suffix))


def out_dir_for(out_parent: pathlib.Path, label: str,
                now: datetime | None = None) -> pathlib.Path:
    """A fresh folder named after when it was made and what was asked for."""
    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H-%M-%S")
    return out_parent / f"{stamp} ({label})"


def copy_all(found: list[Found], out_dir: pathlib.Path) -> tuple[int, list[str]]:
    """Copy into a flat folder per key.  Returns the count and any renames."""
    renamed: list[str] = []
    copied = 0
    for item in found:
        folder = out_dir / item.key
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / item.path.name
        # The same name under two different score folders would otherwise land
        # on itself; keep both rather than lose one silently.
        n = 2
        while dst.exists():
            dst = folder / f"{item.path.stem} ({n}){item.path.suffix}"
            n += 1
        if dst.name != item.path.name:
            renamed.append(f"{item.path} -> {item.key}/{dst.name}")
        shutil.copy2(item.path, dst)
        copied += 1
    return copied, renamed


def report(found: list[Found]) -> None:
    for key in list(KEYS) + [OTHER_DIR]:
        mine = [f for f in found if f.key == key]
        if not mine:
            continue
        stems = sorted({f.path.stem for f in mine}, key=fold_name)
        print(f"  {key:<6} {len(mine):>3} file(s), {len(stems)} score(s)")
        for stem in stems:
            kinds = "+".join(sorted(f.path.suffix.lstrip(".") for f in mine
                                    if f.path.stem == stem))
            print(f"           {stem}  ({kinds})")
    print()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="collect-parts",
        description="Copy the .mscz and .pdf files changed in the last <window> "
                    "into one folder with a C, Bb and Eb sub-folder, ready to "
                    "select and upload.",
    )
    p.add_argument("window", nargs="?", default="1h",
                   help="how far back to look: 1h (default), 90m, 2d, 1w, 1h30m, "
                        "today, yesterday, all, or a moment like '2026-08-21 09:00'")
    p.add_argument("--base-dir", type=pathlib.Path, default=DEFAULT_BASE_DIR,
                   help="library to search (default: the Oficina de Choro folder)")
    p.add_argument("--out", type=pathlib.Path,
                   help="where the collection folder is made (default: a new "
                        f"timestamped folder under {DEFAULT_OUT_DIR})")
    p.add_argument("--dry-run", action="store_true",
                   help="list what would be copied and stop")
    p.add_argument("--open", action="store_true",
                   help="open the folder in Explorer when done")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        cutoff, label = parse_window(args.window)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    root = args.base_dir.resolve()
    if not root.is_dir():
        print(f"error: {root} is not a folder", file=sys.stderr)
        return 2

    out_parent = (args.out or DEFAULT_OUT_DIR).resolve()
    print(f"\nLooking through {root}")
    if cutoff != datetime.min:
        print(f"  for anything touched since {cutoff.strftime('%Y-%m-%d %H:%M:%S')}\n")
    # Collections made earlier are output, not results; never gather them again.
    found = find_recent(root, cutoff,
                        skip=out_parent if out_parent.is_relative_to(root) else None)
    if not found:
        print(f"  nothing changed in that window ({label})\n")
        return 1
    report(found)

    if args.dry_run:
        print(f"  {len(found)} file(s) would be copied under {out_parent}\n")
        return 0

    out_dir = out_dir_for(out_parent, label)
    copied, renamed = copy_all(found, out_dir)
    print(f"  {copied} file(s) copied to {out_dir}")
    for note in renamed:
        print(f"    ! renamed to avoid a clash: {note}")
    empty = [k for k in KEYS if not any(f.key == k for f in found)]
    if empty:
        print(f"  (nothing for {', '.join(empty)})")
    print()
    if args.open:
        os.startfile(out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
