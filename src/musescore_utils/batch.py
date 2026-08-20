"""make-parts-batch: run the make-parts routine over a whole folder of scores.

Same work as make-parts, once per file: open it in MuseScore, then title,
transpose, recolour and save it under each wanted key.  The scores in the folder
are all assumed to be written for the same instrument (--source-key), since that
is what decides how much each pass has to transpose.

Old scores get MuseScore's "this file was last saved in MuseScore 3.x" notice on
open, which is clicked through automatically (app.dismiss_notice).
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys
import time

from . import cli, layout, ui, win32
from .app import MuseScore
from .music import KEYS, key_name
from .score_file import read_score
from .ui import UiError

#: Files this tool produced itself: "(Bb) (Composição Coletiva) Deu Samba.mscz".
OUR_OUTPUT_RE = re.compile(r"^\((C|Bb|Eb)\)\s", re.I)
#: Give up rather than march through a whole folder failing the same way.
MAX_CONSECUTIVE_FAILURES = 3


def _under(path: pathlib.Path, folder: pathlib.Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except (ValueError, OSError):
        return False


def find_scores(root: pathlib.Path, base_dir: pathlib.Path) -> list[pathlib.Path]:
    """Every score under ``root``, skipping our own output and MuseScore's junk."""
    found: list[pathlib.Path] = []
    for path in sorted(root.rglob("*.mscz")):
        if any(part.startswith(".") for part in path.parts):
            continue  # MuseScore's backup folders
        if OUR_OUTPUT_RE.match(path.name):
            continue  # a part we generated earlier
        if _under(path, base_dir):
            continue  # inside the output library
        found.append(path)
    return found


def brief(job: cli.Job, minor: bool) -> str:
    keys = ", ".join(plan.key for plan in job.plans)
    return (f"{job.source.name}\n      -> {job.name!r}, "
            f"{key_name(job.info.fifths, minor)} ({job.info.fifths:+d})  [{keys}]")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="make-parts-batch",
        description="Produce the C / Bb / Eb versions of every score in a folder.",
    )
    p.add_argument("folder", type=pathlib.Path, nargs="?",
                   help="folder to scan recursively for .mscz files")
    p.add_argument("--source-key", choices=list(KEYS),
                   help="the instrument key EVERY score in the folder is written for")
    cli.add_common_args(p)
    p.add_argument("--song", help="song name for every score (default: each score's own title)")
    p.add_argument("--limit", type=int, help="only do the first N scores found")
    p.add_argument("--skip-existing", action="store_true",
                   help="skip a score whose output files all exist already")
    p.add_argument("--stop-on-error", action="store_true",
                   help="stop at the first score that fails (default: carry on)")
    args = p.parse_args(argv)
    cli.check_targets(p, args)
    if not (args.print_layout or args.windows):
        if args.folder is None:
            p.error("a folder to scan is required")
        if args.source_key is None:
            p.error("--source-key is required: it says which instrument the scores "
                    "in the folder are written for, and so how far to transpose")
    return args


def build_jobs(args) -> tuple[list[cli.Job], list[tuple[pathlib.Path, str]]]:
    jobs: list[cli.Job] = []
    skipped: list[tuple[pathlib.Path, str]] = []
    for path in find_scores(args.folder.resolve(), args.base_dir):
        try:
            info = read_score(path)
        except Exception as exc:  # a corrupt or not-really-a-score file
            skipped.append((path, f"cannot be read ({exc})"))
            continue
        try:
            job = cli.build_job(
                source=path, info=info, source_key=args.source_key, targets=args.targets,
                base_dir=args.base_dir, song=args.song, collective=args.collective,
                composer=args.composer, subtitle=args.subtitle,
                piano_mode_all=args.piano_mode, piano_mode_off=args.no_piano_mode,
            )
        except ValueError as exc:
            skipped.append((path, str(exc)))
            continue
        if args.skip_existing and all(
            out.exists() for plan in job.plans for out in (plan.mscz, plan.pdf)
        ):
            skipped.append((path, "already done"))
            continue
        jobs.append(job)
        if args.limit and len(jobs) >= args.limit:
            break
    return jobs, skipped


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    win32.ensure_dpi_aware()
    if cli.diagnostics(args):
        return 0

    applied = layout.load_overrides()
    if applied:
        print(f"layout overrides applied: {', '.join(applied)}")

    if not args.folder.is_dir():
        print(f"error: {args.folder} is not a folder", file=sys.stderr)
        return 2

    jobs, skipped = build_jobs(args)
    run_dir = cli.run_dir_for(args)

    print(f"\n{len(jobs)} score(s) under {args.folder.resolve()}, all read as "
          f"{args.source_key} instrument parts\n")
    for n, job in enumerate(jobs, 1):
        if args.dry_run:
            print(f"  [{n}/{len(jobs)}] " + brief(job, args.minor))
            print(cli.describe_job(job, args.minor, indent="        "), "\n")
        else:
            print(f"  [{n}/{len(jobs)}] " + brief(job, args.minor))
    for path, why in skipped:
        print(f"  -- skipping {path.name}: {why}")
    if run_dir is not None:
        print(f"\n  Copies of everything produced go to {run_dir}")
    print()

    if not jobs:
        print("nothing to do", file=sys.stderr)
        return 2
    if args.dry_run:
        return 0
    if not args.yes and not cli.ask(f"Produce {sum(len(j.plans) for j in jobs)} "
                                    f"version(s) of {len(jobs)} score(s)?", default=False):
        return 1

    clipboard = ui.read_clipboard()
    cli.announce_start()
    ms = MuseScore(settle=args.settle)
    done: list[cli.Job] = []
    failures: list[tuple[cli.Job, str]] = []
    consecutive = 0
    try:
        for n, job in enumerate(jobs, 1):
            started = time.monotonic()
            print(f"[{n}/{len(jobs)}] {job.source.name}")
            try:
                ms.open_score(job.source)
                cli.run_job(ms, job, minor=args.minor, base_dir=args.base_dir,
                            run_dir=run_dir)
                done.append(job)
                consecutive = 0
                print(f"  done in {time.monotonic() - started:.0f}s\n")
            except (UiError, TimeoutError) as exc:
                failures.append((job, str(exc)))
                consecutive += 1
                print(f"  !! failed: {exc}\n", file=sys.stderr)
            # Close whatever is open either way, so the next score starts clean.
            try:
                # Only ever close the document we opened - never a window the
                # user had open beside it.
                ms.close_document(expect={job.source.stem} |
                                  {plan.mscz.stem for plan in job.plans})
            except (UiError, TimeoutError) as exc:
                print(f"  ! could not close the document: {exc}", file=sys.stderr)
            if failures and args.stop_on_error:
                print("stopping after the first failure (--stop-on-error)", file=sys.stderr)
                break
            if consecutive >= MAX_CONSECUTIVE_FAILURES:
                print(f"stopping: {consecutive} scores in a row failed - something is "
                      "wrong with the setup rather than with the files", file=sys.stderr)
                break
    finally:
        ui.restore_clipboard(clipboard)

    cli.summarize(done, run_dir)
    if failures:
        print(f"\n  {len(failures)} score(s) failed:")
        for job, why in failures:
            print(f"    {job.source.name}: {why}")
    return 1 if failures or any(j.problems for j in done) else 0


if __name__ == "__main__":
    raise SystemExit(main())
