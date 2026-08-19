"""make-parts: turn the score open in MuseScore into its C, Bb and Eb parts.

One document, three passes.  The score that is open - including any manual edits
that were never saved - is retitled, transposed, recoloured and saved under each
key in turn, so every version carries the same content.  Nothing is ever
re-opened and the file it came from is never written to.
"""

from __future__ import annotations

import argparse
import pathlib
import sys
import time
from dataclasses import dataclass, field

from . import layout, score_file, ui, win32
from .app import MuseScore
from .music import (
    INSTRUMENTS,
    KEYS,
    Transposition,
    key_name,
    strip_title_suffix,
    title_suffix,
    transposition_between,
)
from .score_file import ScoreInfo, read_score, resolve_folder, score_name
from .ui import UiError

DEFAULT_BASE_DIR = pathlib.Path(
    r"C:\Users\hipop\OneDrive\Documentos\Partituras\Oficina de Choro"
)
# What --collective stamps on a collectively composed piece.
COLLECTIVE_COMPOSER = "Oficina de Choro"
COLLECTIVE_SUBTITLE = "Composição Coletiva"
COLLECTIVE_PREFIX = "(Composição Coletiva) "
TOM_PREFIX = "Tom: "


@dataclass
class VersionPlan:
    key: str
    title: str
    #: transposition from the *previous* pass, since the passes chain
    transposition: Transposition | None
    predicted_fifths: int
    mscz: pathlib.Path
    pdf: pathlib.Path
    #: filled in during the run, read off MuseScore's Transpose dialog
    fifths: int | None = None
    tom: str = ""
    problems: list[str] = field(default_factory=list)


# --- planning ---------------------------------------------------------------
def build_plan(args, song: str, name: str, source_key: str, source_fifths: int) -> list[VersionPlan]:
    """One pass per key, each transposing on from where the last one left off."""
    order = [source_key] + [k for k in KEYS if k != source_key]
    order = [k for k in order if k in args.targets]
    plans: list[VersionPlan] = []
    previous_key, fifths = source_key, source_fifths
    for key in order:
        transposition = transposition_between(previous_key, key)
        if transposition:
            fifths += transposition.fifths_delta
        folder = resolve_folder(args.base_dir / INSTRUMENTS[key].folder, name)
        base = f"({key}) {folder.name}"
        plans.append(
            VersionPlan(
                key=key,
                title=f"{song} {title_suffix(key)}",
                transposition=transposition,
                predicted_fifths=fifths,
                mscz=folder / f"{base}.mscz",
                pdf=folder / f"{base}.pdf",
            )
        )
        previous_key = key
    return plans


def describe(source: pathlib.Path | None, info: ScoreInfo, song: str, name: str,
             source_key: str, plans: list[VersionPlan], subtitle: str | None,
             composer: str | None, minor: bool) -> str:
    lines = [
        "",
        f"Open score   : {source if source else '(unsaved score)'}",
        f"  title      : {info.title!r} -> song name {song!r}",
        f"  written for: {source_key} instruments",
        f"  score name : {name!r}",
        f"  subtitle   : {subtitle!r}" if subtitle else "  subtitle   : left as it is",
        f"  composer   : {composer!r}" if composer else "  composer   : left as it is",
        "",
        "  The score in MuseScore is edited in place, three times over, and saved",
        "  under each key - unsaved manual edits are kept and reach all versions.",
        "",
        "Passes:",
    ]
    for n, plan in enumerate(plans, 1):
        move = str(plan.transposition) if plan.transposition else "no transposition"
        lines += [
            f"  {n}. [{plan.key:>2}] {plan.title!r}",
            f"        {move}, then Tom: {key_name(plan.predicted_fifths, minor)} (expected)",
            f"        -> {plan.mscz}",
        ]
        existing = [p.name for p in (plan.mscz, plan.pdf) if p.exists()]
        if existing:
            lines.append(f"        !! replacing {len(existing)} existing file(s)")
    return "\n".join(lines + [""])


# --- one pass ---------------------------------------------------------------
def run_pass(ms: MuseScore, plan: VersionPlan, *, first: bool, subtitle: str | None,
             composer: str | None, piano_mode: bool, minor: bool) -> None:
    ms.log(f"[{plan.key}] {plan.title}")
    ms.require_no_modal()
    ms.set_frame_text("title", plan.title)
    if first:
        # Subtitle and composer say what the piece is, not which key it is in,
        # so they only need writing once.
        if subtitle is not None:
            ms.set_frame_text("subtitle", subtitle)
        if composer is not None:
            ms.set_frame_text("composer", composer)
    if plan.transposition:
        ms.transpose(plan.transposition)
    # Read the key *after* transposing: that is the key this part is written in.
    plan.fifths = ms.read_key_fifths()
    plan.tom = key_name(plan.fifths, minor=minor)
    ms.set_frame_text("lyricist", TOM_PREFIX + plan.tom)
    ms.run_plugin(piano_mode=piano_mode)
    ms.save_as(plan.mscz)
    ms.export_pdf(plan.pdf)


def verify(plan: VersionPlan, subtitle: str | None, composer: str | None) -> list[str]:
    problems: list[str] = []
    for path in (plan.mscz, plan.pdf):
        if not path.exists():
            problems.append(f"{path.name} was not created")
    if not plan.mscz.exists():
        return problems
    saved = read_score(plan.mscz)
    checks = {"title": plan.title, "lyricist": TOM_PREFIX + plan.tom}
    if subtitle is not None:
        checks["subtitle"] = subtitle
    if composer is not None:
        checks["composer"] = composer
    for kind, expected in checks.items():
        actual = getattr(saved, kind).strip()
        if actual != expected:
            problems.append(f"{kind} is {actual!r}, expected {expected!r}")
        if saved.counts.get(kind, 0) > 1:
            problems.append(f"the score has {saved.counts[kind]} {kind} texts, expected 1")
    if plan.fifths is not None and saved.fifths != plan.fifths:
        problems.append(
            f"key signature is {key_name(saved.fifths)} ({saved.fifths:+d}) but the "
            f"Transpose dialog read {key_name(plan.fifths)} ({plan.fifths:+d})"
        )
    if plan.fifths != plan.predicted_fifths:
        problems.append(
            f"key ended up as {key_name(plan.fifths or 0)}, expected "
            f"{key_name(plan.predicted_fifths)} - check the transposition"
        )
    return problems


# --- cli --------------------------------------------------------------------
def ask(question: str, default: bool = True) -> bool:
    answer = input(f"{question} {'[Y/n]' if default else '[y/N]'} ").strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes", "s", "sim")


def choose_key(prompt: str) -> str:
    while True:
        answer = input(f"{prompt} ({'/'.join(KEYS)}): ").strip()
        for key in KEYS:
            if answer.lower() == key.lower():
                return key
        print(f"  please answer one of {', '.join(KEYS)}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="make-parts",
        description="Produce the C, Bb and Eb versions of the score open in MuseScore.",
    )
    p.add_argument("--source-key", choices=list(KEYS),
                   help="which instrument the open score is currently written for")
    p.add_argument("--targets", default=",".join(KEYS),
                   help="comma separated subset of C,Bb,Eb to produce (default: all)")
    p.add_argument("--song", help="song name for the title (default: read from the score)")
    p.add_argument("--score-name", help="folder / file base name (default: from the song name)")
    p.add_argument("--collective", action="store_true",
                   help=f"collectively composed piece: composer {COLLECTIVE_COMPOSER!r}, "
                        f"subtitle {COLLECTIVE_SUBTITLE!r} and files named "
                        f"'(Bb) {COLLECTIVE_PREFIX}Song'")
    p.add_argument("--composer", help="composer text to write (implied by --collective)")
    p.add_argument("--subtitle", help="subtitle text to write (implied by --collective)")
    p.add_argument("--minor", action="store_true",
                   help="write the Tom: text as a minor key (A -> F#m)")
    p.add_argument("--file", type=pathlib.Path,
                   help="read the song name from this .mscz instead of the open score")
    p.add_argument("--base-dir", type=pathlib.Path, default=DEFAULT_BASE_DIR)
    p.add_argument("--piano-mode", action="store_true",
                   help="tick the plugin's piano mode (Eb/Bb instead of D#/A#)")
    p.add_argument("--dry-run", action="store_true", help="print the plan and stop")
    p.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation")
    p.add_argument("--settle", type=float, default=1.0,
                   help="multiplier for UI waits; raise it on a slow machine")
    p.add_argument("--print-layout", action="store_true",
                   help="print the measured UI coordinates as JSON and exit")
    p.add_argument("--windows", action="store_true",
                   help="list MuseScore's windows (for adjusting coordinates) and exit")
    args = p.parse_args(argv)
    args.targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    unknown = [t for t in args.targets if t not in KEYS]
    if unknown:
        p.error(f"unknown target key(s): {', '.join(unknown)}")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    win32.ensure_dpi_aware()

    if args.print_layout:
        print(layout.dump_defaults())
        return 0
    if args.windows:
        for w in win32.find_windows(exe_regex=layout.WINDOWS["exe"]):
            print(f"{w.cls:<34} {str(w.rect):<28} {w.title!r}")
        return 0

    applied = layout.load_overrides()
    if applied:
        print(f"layout overrides applied: {', '.join(applied)}")

    ms = MuseScore(settle=args.settle)
    try:
        window_title = ms.window.title
    except UiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    # The open document is the source; its file is only read for the song name.
    source = args.file.resolve() if args.file else score_file.active_score(window_title)
    if args.file and not source.exists():
        print(f"error: {source} does not exist", file=sys.stderr)
        return 2
    info = read_score(source) if source else ScoreInfo(path=pathlib.Path())

    song = args.song or strip_title_suffix(info.title)
    if not song:
        print("error: could not work out the song name; pass --song", file=sys.stderr)
        return 2
    prefix = COLLECTIVE_PREFIX if args.collective else ""
    name = args.score_name or score_name(song, prefix)
    subtitle = args.subtitle or (COLLECTIVE_SUBTITLE if args.collective else None)
    composer = args.composer or (COLLECTIVE_COMPOSER if args.collective else None)
    source_key = args.source_key or choose_key("Which instrument is this score written for?")

    plans = build_plan(args, song, name, source_key, info.fifths)
    if not plans:
        print("error: no target keys left to produce", file=sys.stderr)
        return 2
    print(describe(source, info, song, name, source_key, plans, subtitle, composer, args.minor))

    if args.dry_run:
        return 0
    if not args.yes and not ask("Proceed?", default=False):
        return 1

    clipboard = ui.read_clipboard()
    print("\nHands off the mouse and keyboard - starting in 3s "
          "(slam the pointer into a screen corner to abort)\n")
    time.sleep(3)

    try:
        ms.bind_active()
        for n, plan in enumerate(plans):
            started = time.monotonic()
            run_pass(ms, plan, first=n == 0, subtitle=subtitle, composer=composer,
                     piano_mode=args.piano_mode, minor=args.minor)
            plan.problems = verify(plan, subtitle, composer)
            status = "ok" if not plan.problems else "PROBLEMS"
            print(f"  {status} in {time.monotonic() - started:.0f}s\n")
    except (UiError, TimeoutError) as exc:
        print(f"\nerror: {exc}", file=sys.stderr)
        print("The score is still open with the edits made so far; undo what you "
              "do not want (Ctrl+Z) before running again.", file=sys.stderr)
        return 1
    finally:
        ui.restore_clipboard(clipboard)

    print("Summary")
    for plan in plans:
        if plan.problems:
            print(f"  [{plan.key}] PROBLEMS in {plan.mscz.parent}")
            for problem in plan.problems:
                print(f"        - {problem}")
        else:
            print(f"  [{plan.key}] {plan.mscz.parent}  (.mscz + .pdf, Tom: {plan.tom})")
    return 1 if any(p.problems for p in plans) else 0


if __name__ == "__main__":
    raise SystemExit(main())
