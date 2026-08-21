"""make-parts: turn the score open in MuseScore into its C, Bb and Eb parts.

One document, three passes.  The score that is open - including any manual edits
that were never saved - is retitled, transposed, recoloured and saved under each
key in turn, so every version carries the same content.  Nothing is ever
re-opened and the file it came from is never written to.

The per-document work (build a Job, run it, verify it, copy what came out) lives
in functions here so that make-parts-batch can drive the same routine over a
whole folder; see batch.py.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime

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
from .score_file import (
    ScoreInfo,
    find_date,
    named_collective,
    parse_key_text,
    part_base_name,
    read_score,
    resolve_folder,
    score_name,
    strip_name_prefixes,
)
from .ui import UiError

DEFAULT_BASE_DIR = pathlib.Path(
    r"C:\Users\hipop\OneDrive\Documentos\Partituras\Oficina de Choro"
)
# Everything a run produces is also copied here, into a folder named after the
# moment the run started, so that what is *new* can be found (and uploaded)
# without hunting through the library.
DEFAULT_RUNS_DIR = pathlib.Path(os.path.expanduser("~")) / "Documents" / "musescore-utils runs"

# What --collective stamps on a collectively composed piece.
COLLECTIVE_COMPOSER = "Oficina de Choro"
COLLECTIVE_SUBTITLE = "Composição Coletiva"
COLLECTIVE_PREFIX = "(Composição Coletiva) "
TOM_PREFIX = "Tom: "
# The C part is the one piano and guitar players read, and they expect flats, so
# it always gets the plugin's piano mode (Eb/Bb instead of D#/A#).
PIANO_MODE_KEYS = ("C",)


@dataclass
class VersionPlan:
    key: str
    title: str
    #: transposition from the *previous* pass, since the passes chain
    transposition: Transposition | None
    predicted_fifths: int
    mscz: pathlib.Path
    pdf: pathlib.Path
    piano_mode: bool = False
    #: what the Transpose dialog said, in the concert pitch it reports
    ui_fifths: int | None = None
    #: the key this version is written in; the saved file has the last word
    fifths: int | None = None
    tom: str = ""
    lyricist: str = ""
    copies: list[pathlib.Path] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


@dataclass
class Job:
    """Everything one document needs, decided before MuseScore is touched."""

    source: pathlib.Path | None
    info: ScoreInfo
    song: str
    name: str
    source_key: str
    subtitle: str | None
    composer: str | None
    #: lyricist lines to keep above the "Tom: ..." one (the style of the piece)
    keep_lines: list[str]
    #: write "Tom:" as a minor key - asked for, or inherited from the score
    minor: bool
    #: state the relative major and minor both, as the score itself did
    dual: bool
    #: how minor / dual / the name were decided, for the plan to show
    notes: list[str]
    plans: list[VersionPlan]

    @property
    def problems(self) -> bool:
        return any(p.problems for p in self.plans)

    def tom_for(self, fifths: int) -> str:
        """The key as this score states keys: "F", "Dm", or "F/Dm"."""
        key = key_name(fifths, minor=self.minor)
        if self.dual:
            key += "/" + key_name(fifths, minor=not self.minor)
        return key

    def lyricist_for(self, fifths: int) -> str:
        """What the whole lyricist frame should say for a version in this key."""
        return "\n".join(self.keep_lines + [TOM_PREFIX + self.tom_for(fifths)])


# --- planning ---------------------------------------------------------------
def collective_subtitle(existing: str) -> str:
    """"Composição Coletiva", keeping the date the old subtitle carried.

    Their subtitles say when the piece was written ("Composição coletiva da
    Oficina de Choro do dia 15/07/2026"); the wording is standardised but that
    date is the one thing that cannot be reconstructed, so it is carried over.
    """
    date = find_date(existing)
    return f"{COLLECTIVE_SUBTITLE} {date}" if date else COLLECTIVE_SUBTITLE


def build_job(
    *,
    source: pathlib.Path | None,
    info: ScoreInfo,
    source_key: str,
    targets: list[str],
    base_dir: pathlib.Path,
    song: str | None = None,
    name: str | None = None,
    collective: bool = False,
    composer: str | None = None,
    subtitle: str | None = None,
    minor: bool = False,
    piano_mode_all: bool = False,
    piano_mode_off: bool = False,
) -> Job:
    notes: list[str] = []
    song = (song or "").strip() or strip_title_suffix(info.title)
    if not song and source is not None:
        song = strip_name_prefixes(source.stem).replace("-", " ").replace("_", " ").strip()
        notes.append("song name taken from the file name")
    if not song:
        raise ValueError("could not work out the song name")

    # A score that is already filed in the library keeps the name it has there,
    # instead of a fresh one from its title: the two drift apart ("Ache o Pato!"
    # against the folder "Ache O Pato"), and a new spelling would put the next
    # key in a second folder beside the first.
    filed_as = part_base_name(source.stem) if source is not None else ""
    if name:
        pass  # --score-name wins over everything
    elif filed_as:
        name = filed_as
        if collective and not named_collective(name):
            name = COLLECTIVE_PREFIX + name
        notes.append(f"kept the name it is already filed under, {name!r}")
    else:
        prefix = ""
        if collective:
            prefix = COLLECTIVE_PREFIX
        elif source is not None and named_collective(source.stem, source.parent.name):
            prefix = COLLECTIVE_PREFIX
            notes.append("named as a collective piece, after the score's own name")
        name = score_name(song, prefix)
    if subtitle is None and collective:
        subtitle = collective_subtitle(info.subtitle)
    if composer is None and collective:
        composer = COLLECTIVE_COMPOSER

    # The lyricist frame says how this score states its key: minor or major, one
    # key or the relative pair, and with what above it.  None of that changes
    # when the music is transposed, so it is read once and reused.
    key_text = parse_key_text(info.lyricist)
    if key_text.minor and not minor:
        minor = True
    if info.lyricist and (key_text.minor is not None or key_text.keep):
        notes.append(f"lyricist {info.lyricist.replace(chr(10), ' / ')!r} read as "
                     f"{' / '.join(key_text.keep + ['<key>']) or '<key>'}"
                     f"{' (minor)' if minor else ''}{' (relative pair)' if key_text.dual else ''}")

    # One pass per key, each transposing on from where the last one left off.
    order = [source_key] + [k for k in KEYS if k != source_key]
    order = [k for k in order if k in targets]
    plans: list[VersionPlan] = []
    previous_key, fifths = source_key, info.fifths
    for key in order:
        transposition = transposition_between(previous_key, key)
        if transposition:
            fifths += transposition.fifths_delta
        folder = resolve_folder(base_dir / INSTRUMENTS[key].folder, name)
        base = f"({key}) {folder.name}"
        plans.append(
            VersionPlan(
                key=key,
                title=f"{song} {title_suffix(key)}",
                transposition=transposition,
                predicted_fifths=fifths,
                mscz=folder / f"{base}.mscz",
                pdf=folder / f"{base}.pdf",
                piano_mode=(not piano_mode_off) and (piano_mode_all or key in PIANO_MODE_KEYS),
            )
        )
        previous_key = key

    return Job(
        source=source,
        info=info,
        song=song,
        name=name,
        source_key=source_key,
        subtitle=subtitle,
        composer=composer,
        keep_lines=key_text.keep,
        minor=minor,
        dual=key_text.dual,
        notes=notes,
        plans=plans,
    )


def describe_job(job: Job, indent: str = "") -> str:
    minor = job.minor
    lines = [
        f"Score        : {job.source if job.source else '(unsaved score)'}",
        f"  title      : {job.info.title!r} -> song name {job.song!r}",
        f"  written for: {job.source_key} instruments, key "
        f"{key_name(job.info.fifths, minor)} ({job.info.fifths:+d})",
        f"  score name : {job.name!r}",
        f"  subtitle   : {job.subtitle!r}" if job.subtitle else "  subtitle   : left as it is",
        f"  composer   : {job.composer!r}" if job.composer else "  composer   : left as it is",
    ] + [f"  note       : {note}" for note in job.notes]
    for n, plan in enumerate(job.plans, 1):
        move = str(plan.transposition) if plan.transposition else "no transposition"
        lines += [
            f"  {n}. [{plan.key:>2}] {plan.title!r}",
            f"        {move}, then {job.lyricist_for(plan.predicted_fifths).splitlines()[-1]}"
            f" (expected)"
            f"{', piano mode' if plan.piano_mode else ''}",
            f"        -> {plan.mscz}",
        ]
        existing = [p.name for p in (plan.mscz, plan.pdf) if p.exists()]
        if existing:
            lines.append(f"        !! replacing {len(existing)} existing file(s)")
    return "\n".join(indent + line for line in lines)


# --- running ---------------------------------------------------------------
def run_pass(ms: MuseScore, plan: VersionPlan, job: Job, *, first: bool) -> None:
    ms.log(f"[{plan.key}] {plan.title}")
    ms.require_no_modal()
    ms.set_frame_text("title", plan.title)
    if first:
        # Subtitle and composer say what the piece is, not which key it is in,
        # so they only need writing once.
        if job.subtitle is not None:
            ms.set_frame_text("subtitle", job.subtitle)
        if job.composer is not None:
            ms.set_frame_text("composer", job.composer)
    if plan.transposition:
        ms.transpose(plan.transposition)
    # Read the key *after* transposing.  The dialog reports the concert key, so
    # a staff whose instrument transposes needs shifting to get the key the part
    # is really written in.
    plan.ui_fifths = ms.read_key_fifths()
    plan.fifths = plan.ui_fifths + job.info.staff_fifths
    if job.info.staff_fifths:
        ms.log(f"    the staff transposes ({job.info.staff_fifths:+d} fifths), so it is "
               f"written in {key_name(plan.fifths, job.minor)}, not "
               f"{key_name(plan.ui_fifths, job.minor)}")
    plan.tom = job.tom_for(plan.fifths)
    plan.lyricist = job.lyricist_for(plan.fifths)
    ms.set_frame_text("lyricist", plan.lyricist)
    ms.run_plugin(piano_mode=plan.piano_mode)
    ms.save_as(plan.mscz)
    settle_key(ms, plan, job)
    ms.export_pdf(plan.pdf)


def settle_key(ms: MuseScore, plan: VersionPlan, job: Job) -> None:
    """Let the saved file settle what key this version is really in.

    The score itself is the only place the key can be read without doubt: the
    Transpose dialog reports concert pitch, and any reading that is off leaves
    the wrong key in the text while the notes are perfectly right.  So the file
    MuseScore just wrote has the last word, and when it disagrees the text is
    corrected and saved again - before the PDF is made from it.
    """
    saved = read_score(plan.mscz).fifths
    if saved == plan.fifths:
        return
    ms.log(f"  ! the saved score is in {key_name(saved, job.minor)} ({saved:+d}), not "
           f"{key_name(plan.fifths or 0, job.minor)} ({plan.fifths or 0:+d}) as read off "
           f"the dialog; correcting the key text")
    plan.fifths = saved
    plan.tom = job.tom_for(saved)
    plan.lyricist = job.lyricist_for(saved)
    ms.set_frame_text("lyricist", plan.lyricist)
    ms.save(plan.mscz)


def _flat(text: str) -> str:
    """Compare frame texts without caring about stray blank lines or spacing."""
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def verify(plan: VersionPlan, job: Job) -> list[str]:
    problems: list[str] = []
    for path in (plan.mscz, plan.pdf):
        if not path.exists():
            problems.append(f"{path.name} was not created")
    if not plan.mscz.exists():
        return problems
    saved = read_score(plan.mscz)
    checks = {"title": plan.title, "lyricist": plan.lyricist}
    if job.subtitle is not None:
        checks["subtitle"] = job.subtitle
    if job.composer is not None:
        checks["composer"] = job.composer
    for kind, expected in checks.items():
        actual = getattr(saved, kind)
        if _flat(actual) != _flat(expected):
            problems.append(f"{kind} is {actual!r}, expected {expected!r}")
        if saved.counts.get(kind, 0) > 1:
            problems.append(f"the score has {saved.counts[kind]} {kind} texts, expected 1")
    if plan.fifths is not None and saved.fifths != plan.fifths:
        problems.append(
            f"key signature is {key_name(saved.fifths)} ({saved.fifths:+d}) but the "
            f"key text says {key_name(plan.fifths)} ({plan.fifths:+d})"
        )
    if plan.fifths != plan.predicted_fifths:
        problems.append(
            f"key ended up as {key_name(plan.fifths or 0)}, expected "
            f"{key_name(plan.predicted_fifths)} - check the transposition"
        )
    return problems


def copy_outputs(plan: VersionPlan, base_dir: pathlib.Path,
                 run_dir: pathlib.Path | None) -> list[pathlib.Path]:
    """Copy this version's files into the run folder, keeping the key/score tree."""
    if run_dir is None:
        return []
    out: list[pathlib.Path] = []
    for src in (plan.mscz, plan.pdf):
        if not src.exists():
            continue
        try:
            relative = src.relative_to(base_dir)
        except ValueError:
            relative = pathlib.Path(src.name)
        dst = run_dir / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        out.append(dst)
    return out


def run_job(ms: MuseScore, job: Job, *, base_dir: pathlib.Path,
            run_dir: pathlib.Path | None) -> None:
    """Run every pass of one document.  Raises if a step fails."""
    for n, plan in enumerate(job.plans):
        started = time.monotonic()
        run_pass(ms, plan, job, first=n == 0)
        plan.problems = verify(plan, job)
        plan.copies = copy_outputs(plan, base_dir, run_dir)
        status = "ok" if not plan.problems else "PROBLEMS"
        print(f"  {status} in {time.monotonic() - started:.0f}s\n")


def summarize(jobs: list[Job], run_dir: pathlib.Path | None) -> None:
    print("Summary")
    copied = 0
    for job in jobs:
        if len(jobs) > 1:
            print(f"  {job.name}")
        for plan in job.plans:
            copied += len(plan.copies)
            pad = "    " if len(jobs) > 1 else "  "
            if plan.problems:
                print(f"{pad}[{plan.key}] PROBLEMS in {plan.mscz.parent}")
                for problem in plan.problems:
                    print(f"{pad}      - {problem}")
            else:
                print(f"{pad}[{plan.key}] {plan.mscz.parent}  (.mscz + .pdf, "
                      f"Tom: {plan.tom}{', piano mode' if plan.piano_mode else ''})")
    if run_dir is not None:
        print(f"\n  {copied} file(s) copied to {run_dir}")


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


def add_common_args(p: argparse.ArgumentParser) -> None:
    """Flags shared by make-parts and make-parts-batch."""
    p.add_argument("--targets", default=",".join(KEYS),
                   help="comma separated subset of C,Bb,Eb to produce (default: all)")
    p.add_argument("--collective", action="store_true",
                   help=f"collectively composed piece: composer {COLLECTIVE_COMPOSER!r}, "
                        f"subtitle {COLLECTIVE_SUBTITLE!r} (keeping any date the old "
                        f"subtitle had) and files named '(Bb) {COLLECTIVE_PREFIX}Song'")
    p.add_argument("--composer", help="composer text to write (implied by --collective)")
    p.add_argument("--subtitle", help="subtitle text to write (implied by --collective)")
    p.add_argument("--minor", action="store_true",
                   help="write every Tom: text as a minor key (A -> F#m); by "
                        "default that is taken from what the score's own Tom: line said")
    p.add_argument("--base-dir", type=pathlib.Path, default=DEFAULT_BASE_DIR)
    p.add_argument("--run-dir", type=pathlib.Path,
                   help="copy everything produced here (default: a new timestamped "
                        f"folder under {DEFAULT_RUNS_DIR})")
    p.add_argument("--no-run-dir", action="store_true",
                   help="do not copy the output anywhere else")
    p.add_argument("--piano-mode", action="store_true",
                   help="tick the plugin's piano mode for every key, not just "
                        f"{'/'.join(PIANO_MODE_KEYS)}")
    p.add_argument("--no-piano-mode", action="store_true",
                   help="never tick piano mode, not even for the C part")
    p.add_argument("--dry-run", action="store_true", help="print the plan and stop")
    p.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation")
    p.add_argument("--settle", type=float, default=1.0,
                   help="multiplier for UI waits; raise it on a slow machine")
    p.add_argument("--print-layout", action="store_true",
                   help="print the measured UI coordinates as JSON and exit")
    p.add_argument("--windows", action="store_true",
                   help="list MuseScore's windows (for adjusting coordinates) and exit")


def check_targets(p: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    args.targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    unknown = [t for t in args.targets if t not in KEYS]
    if unknown:
        p.error(f"unknown target key(s): {', '.join(unknown)}")


def run_dir_for(args: argparse.Namespace) -> pathlib.Path | None:
    if args.no_run_dir:
        return None
    if args.run_dir:
        return args.run_dir
    return DEFAULT_RUNS_DIR / datetime.now().strftime("%Y-%m-%d %H-%M-%S")


def diagnostics(args: argparse.Namespace) -> bool:
    """--print-layout / --windows; True when one of them ran."""
    if args.print_layout:
        print(layout.dump_defaults())
        return True
    if args.windows:
        for w in win32.find_windows(exe_regex=layout.WINDOWS["exe"]):
            print(f"{w.cls:<34} {str(w.rect):<28} {w.title!r}")
        return True
    return False


def announce_start() -> None:
    print("\nHands off the mouse and keyboard - starting in 3s "
          "(slam the pointer into a screen corner to abort)\n")
    time.sleep(3)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="make-parts",
        description="Produce the C, Bb and Eb versions of the score open in MuseScore.",
    )
    p.add_argument("--source-key", choices=list(KEYS),
                   help="which instrument the open score is currently written for")
    p.add_argument("--song", help="song name for the title (default: read from the score)")
    p.add_argument("--score-name", help="folder / file base name (default: from the song name)")
    p.add_argument("--file", type=pathlib.Path,
                   help="read the song name from this .mscz instead of the open score")
    add_common_args(p)
    args = p.parse_args(argv)
    check_targets(p, args)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    win32.ensure_dpi_aware()
    if diagnostics(args):
        return 0

    applied = layout.load_overrides()
    if applied:
        print(f"layout overrides applied: {', '.join(applied)}")

    ms = MuseScore(settle=args.settle)
    # The open document is the source; its file is only read for its metadata.
    # With --file there is nothing to ask MuseScore, so it is left alone (and
    # not started) until the run itself needs it.
    if args.file:
        source = args.file.resolve()
        if not source.exists():
            print(f"error: {source} does not exist", file=sys.stderr)
            return 2
    else:
        try:
            window_title = ms.ensure_running().title
        except (UiError, TimeoutError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if window_title.strip() == layout.WINDOWS["generic_dialog_title"]:
            print("error: MuseScore has no score open - open the one you want the "
                  "parts of, or use make-parts-batch, which opens files itself",
                  file=sys.stderr)
            return 2
        source = score_file.active_score(window_title)
    info = read_score(source) if source else ScoreInfo(path=pathlib.Path())
    source_key = args.source_key or choose_key("Which instrument is this score written for?")

    try:
        job = build_job(
            source=source, info=info, source_key=source_key, targets=args.targets,
            base_dir=args.base_dir, song=args.song, name=args.score_name,
            collective=args.collective, composer=args.composer, subtitle=args.subtitle,
            minor=args.minor, piano_mode_all=args.piano_mode,
            piano_mode_off=args.no_piano_mode,
        )
    except ValueError as exc:
        print(f"error: {exc}; pass --song", file=sys.stderr)
        return 2
    if not job.plans:
        print("error: no target keys left to produce", file=sys.stderr)
        return 2

    run_dir = run_dir_for(args)
    print()
    print(describe_job(job))
    print("\n  The score in MuseScore is edited in place and saved under each key -")
    print("  unsaved manual edits are kept and reach all versions.")
    if run_dir is not None:
        print(f"  Copies of everything produced go to {run_dir}")
    print()

    if args.dry_run:
        return 0
    if not args.yes and not ask("Proceed?", default=False):
        return 1

    clipboard = ui.read_clipboard()
    announce_start()
    try:
        ms.ensure_running()
        ms.bind_active()
        run_job(ms, job, base_dir=args.base_dir, run_dir=run_dir)
    except (UiError, TimeoutError) as exc:
        print(f"\nerror: {exc}", file=sys.stderr)
        print("The score is still open with the edits made so far; undo what you "
              "do not want (Ctrl+Z) before running again.", file=sys.stderr)
        return 1
    finally:
        ui.restore_clipboard(clipboard)

    summarize([job], run_dir)
    return 1 if job.problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
