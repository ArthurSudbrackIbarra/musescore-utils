"""One panel per command: the form, the plan it builds, and how it runs.

Each panel is a form over the flags the matching command already takes, and
nothing more: `plan()` works out what would happen (without touching the mouse)
and `execute()` does it, through the very same functions `make-parts`,
`make-parts-batch` and `collect-parts` call.  The app in app.py owns the
screen, the log and the worker thread; a panel only has to answer those two
questions.
"""

from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass, field
from datetime import datetime
from types import SimpleNamespace
from typing import Callable

from rich.table import Table
from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import (
    Button,
    Checkbox,
    Collapsible,
    Input,
    Label,
    RadioButton,
    RadioSet,
    Select,
    SelectionList,
    Static,
)
from textual.widgets.selection_list import Selection

from .. import batch, cli, collect, layout, score_file, ui
from ..app import MuseScore
from ..music import INSTRUMENTS, KEYS, key_name
from ..score_file import DEFAULT_BASE_DIR, ScoreInfo, read_score

#: one colour per part, used everywhere a key is named
KEY_COLOUR = {"C": "#5cc8f5", "Bb": "#e8a33d", "Eb": "#b58cf0", collect.OTHER_DIR: "#7f8899"}

PIANO_CHOICES = [
    ("auto - the C part only", "auto"),
    ("always, every key", "all"),
    ("never, not even C", "off"),
]


def key_text(key: str) -> Text:
    return Text(key, style=f"bold {KEY_COLOUR.get(key, 'white')}")


@dataclass
class RunContext:
    """The hooks a panel gets while it runs, all of them thread-safe."""

    log: Callable[[object], None]
    warn: Callable[[str], None]
    step: Callable[[str], None]  # what is happening right now, for the status line
    advance: Callable[[], None]  # one unit of work done
    should_stop: Callable[[], bool]
    settle: float = 1.0


@dataclass
class Plan:
    """What a panel would do, ready to be shown and then run."""

    heading: str
    #: renderables for the output pane
    lines: list[object] = field(default_factory=list)
    #: what the confirmation asks, e.g. "Produce 3 version(s) of 1 score?"
    confirm: str = ""
    #: units of work, for the progress bar
    total: int = 1
    #: whatever execute() needs
    payload: object = None
    #: set when the plan cannot be run, saying why
    blocked: str = ""


# --- little form helpers ----------------------------------------------------
class Field(Vertical):
    """A labelled form field."""

    def __init__(self, label: str, widget, hint: str = "") -> None:
        super().__init__(classes="field")
        self._label = label
        self._widget = widget
        self._hint = hint

    def compose(self):
        yield Label(self._label, classes="field-label")
        yield self._widget
        if self._hint:
            yield Label(self._hint, classes="field-hint")


def key_choice(id: str, value: str = "C") -> RadioSet:
    """The three instrument keys as radio buttons."""
    return RadioSet(
        *[RadioButton(INSTRUMENTS[k].label, value=k == value) for k in KEYS],
        id=id,
        classes="keys",
    )


def target_choice(id: str) -> SelectionList:
    """Which parts to produce; all three to begin with."""
    return SelectionList(
        *[Selection(INSTRUMENTS[k].label, k, True) for k in KEYS], id=id, classes="targets"
    )


def buttons(run_label: str) -> Horizontal:
    return Horizontal(
        Button("Preview", id="preview", variant="primary"),
        Button(run_label, id="run", variant="success"),
        classes="actions",
    )


class ActionPanel(VerticalScroll):
    """A command's form.  Subclasses answer plan() and execute()."""

    #: does running this take over the mouse and keyboard?
    takes_over = True

    def plan(self) -> Plan:
        raise NotImplementedError

    def execute(self, plan: Plan, ctx: RunContext) -> bool:
        """Do the work.  Runs in a worker thread; True when it all went well."""
        raise NotImplementedError

    # --- shared options ----------------------------------------------------
    def compose_shared(self, prefix: str, *, folder_mode: bool):
        """The flags make-parts and make-parts-batch have in common."""
        yield Field("Targets", target_choice(f"{prefix}-targets"),
                    "the parts to produce")
        yield Checkbox("Collective piece (--collective)", id=f"{prefix}-collective")
        yield Checkbox("State every key as minor (--minor)", id=f"{prefix}-minor")
        with Collapsible(title="More options", id=f"{prefix}-more"):
            yield Field(
                "Composer", Input(placeholder="left as it is", id=f"{prefix}-composer")
            )
            yield Field(
                "Subtitle", Input(placeholder="left as it is", id=f"{prefix}-subtitle")
            )
            yield Field(
                "Piano mode",
                Select(PIANO_CHOICES, value="auto", allow_blank=False, id=f"{prefix}-piano"),
            )
            yield Field(
                "Library",
                Input(value=str(DEFAULT_BASE_DIR), id=f"{prefix}-base-dir"),
                "where the parts are filed, by key then by score",
            )
            yield Field(
                "UI waits",
                Input(value="1.0", id=f"{prefix}-settle", type="number"),
                "multiplier - raise it when MuseScore is slow",
            )
            if not folder_mode:
                yield Field(
                    "Metadata from file",
                    Input(placeholder="(the open score)", id=f"{prefix}-file"),
                    "reads the title and key from this .mscz; the run still "
                    "works on the open document",
                )

    def shared_options(self, prefix: str) -> dict:
        piano = self.query_one(f"#{prefix}-piano", Select).value
        base = self.query_one(f"#{prefix}-base-dir", Input).value.strip()
        return {
            "targets": list(self.query_one(f"#{prefix}-targets", SelectionList).selected),
            "collective": self.query_one(f"#{prefix}-collective", Checkbox).value,
            "minor": self.query_one(f"#{prefix}-minor", Checkbox).value,
            "composer": self.query_one(f"#{prefix}-composer", Input).value.strip() or None,
            "subtitle": self.query_one(f"#{prefix}-subtitle", Input).value.strip() or None,
            "piano_mode_all": piano == "all",
            "piano_mode_off": piano == "off",
            "base_dir": pathlib.Path(base) if base else DEFAULT_BASE_DIR,
        }

    def settle(self, prefix: str) -> float:
        """The UI-wait multiplier, for the panels that drive MuseScore."""
        try:
            field = self.query_one(f"#{prefix}-settle", Input)
        except NoMatches:
            return 1.0
        try:
            return max(0.2, float(field.value))
        except ValueError:
            return 1.0

    def source_key(self, prefix: str) -> str:
        index = self.query_one(f"#{prefix}-source-key", RadioSet).pressed_index
        return KEYS[index if index >= 0 else 0]


# --- make-parts -------------------------------------------------------------
class OpenScorePanel(ActionPanel):
    """The score MuseScore has open, turned into its parts."""

    PREFIX = "open"

    def compose(self):
        yield Static(
            "Works on the document open in MuseScore, unsaved edits included. "
            "One pass per key, chained, so nothing is ever re-opened.",
            classes="blurb",
        )
        yield Field(
            "Written for", key_choice(f"{self.PREFIX}-source-key"),
            "which instrument the open score is written for",
        )
        yield Field(
            "Song", Input(placeholder="from the score's title", id=f"{self.PREFIX}-song")
        )
        yield Field(
            "Score name",
            Input(placeholder="from the song name", id=f"{self.PREFIX}-name"),
            "the folder and file base name",
        )
        yield from self.compose_shared(self.PREFIX, folder_mode=False)
        yield buttons("Run")

    def plan(self) -> Plan:
        options = self.shared_options(self.PREFIX)
        named = self.query_one(f"#{self.PREFIX}-file", Input).value.strip()
        source: pathlib.Path | None
        if named:
            source = pathlib.Path(named).expanduser()
            if not source.exists():
                return Plan(heading="Open score", blocked=f"{source} does not exist")
        else:
            title = current_title()
            if title is None:
                return Plan(
                    heading="Open score",
                    blocked="MuseScore is not running. Start it and open the score "
                            "(the Folder tab opens files itself).",
                )
            if title.strip() == layout.WINDOWS["generic_dialog_title"]:
                return Plan(
                    heading="Open score",
                    blocked="MuseScore has no score open - open one, or use the "
                            "Folder tab.",
                )
            source = score_file.active_score(title)
        info = read_score(source) if source else ScoreInfo(path=pathlib.Path())
        if not options["targets"]:
            return Plan(heading="Open score", blocked="no target keys chosen")
        try:
            job = cli.build_job(
                source=source,
                info=info,
                source_key=self.source_key(self.PREFIX),
                song=self.query_one(f"#{self.PREFIX}-song", Input).value.strip() or None,
                name=self.query_one(f"#{self.PREFIX}-name", Input).value.strip() or None,
                **options,
            )
        except ValueError as exc:
            return Plan(heading="Open score", blocked=f"{exc}; fill in Song")
        return Plan(
            heading=f"Open score - {job.name}",
            lines=[Text(cli.describe_job(job)), job_table(job)],
            confirm=f"Produce {len(job.plans)} version(s) of {job.name!r}?",
            total=len(job.plans),
            payload=job,
        )

    def execute(self, plan: Plan, ctx: RunContext) -> bool:
        job: cli.Job = plan.payload
        ms = MuseScore(log=ctx.log, settle=ctx.settle)
        ctx.step("waiting for MuseScore")
        ms.ensure_running()
        ms.bind_active()

        def on_pass(n, total, version):
            ctx.step(f"{version.key} part - pass {n + 1} of {total}")
            ctx.advance()

        cli.run_job(ms, job, log=ctx.log, on_pass=on_pass)
        ctx.log(job_table(job))
        return not job.problems


# --- make-parts-batch -------------------------------------------------------
class FolderPanel(ActionPanel):
    """Every score in a folder, one after another."""

    PREFIX = "batch"

    #: pending "count the scores in there" timer
    _counting = None

    def compose(self):
        yield Static(
            "Opens every .mscz under a folder in turn - our own output included, "
            "which is how a folder of Bb parts becomes the C ones.",
            classes="blurb",
        )
        yield Field(
            "Folder", Input(placeholder="a folder of scores", id=f"{self.PREFIX}-folder")
        )
        with Horizontal(classes="chips"):
            for key in KEYS:
                yield Button(INSTRUMENTS[key].folder, id=f"pick-{key}",
                             classes="chip", compact=True)
        yield Label("", id="found", classes="field-hint")
        yield Field(
            "Written for", key_choice(f"{self.PREFIX}-source-key"),
            "every score in the folder is read as this instrument's part",
        )
        yield from self.compose_shared(self.PREFIX, folder_mode=True)
        yield Checkbox("Skip scores already done (--skip-existing)",
                       id=f"{self.PREFIX}-skip")
        yield Checkbox("Stop at the first failure (--stop-on-error)",
                       id=f"{self.PREFIX}-stop-on-error")
        yield Field("First N scores only",
                    Input(placeholder="all of them", id=f"{self.PREFIX}-limit",
                          type="integer"))
        yield buttons("Run")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """The three key folders of the library, one click away."""
        if event.button.id and event.button.id.startswith("pick-"):
            event.stop()
            key = event.button.id.removeprefix("pick-")
            base = self.shared_options(self.PREFIX)["base_dir"]
            self.query_one(f"#{self.PREFIX}-folder", Input).value = str(
                base / INSTRUMENTS[key].folder
            )
            self.count_scores()

    def on_input_changed(self, event: Input.Changed) -> None:
        """Count what is in the folder once the typing settles, not per key."""
        if event.input.id != f"{self.PREFIX}-folder":
            return
        if self._counting is not None:
            self._counting.stop()
        self._counting = self.set_timer(0.4, self.count_scores)

    def count_scores(self) -> None:
        """Say how many scores the folder holds, as it is typed."""
        text = self.query_one(f"#{self.PREFIX}-folder", Input).value.strip()
        label = self.query_one("#found", Label)
        folder = pathlib.Path(text).expanduser() if text else None
        if folder is None or not folder.is_dir():
            label.update("")
            return
        found = batch.find_scores(folder)
        label.update(f"{len(found)} score(s) in there" if found else "no scores in there")

    def plan(self) -> Plan:
        text = self.query_one(f"#{self.PREFIX}-folder", Input).value.strip()
        if not text:
            return Plan(heading="Folder", blocked="no folder given")
        folder = pathlib.Path(text).expanduser()
        if not folder.is_dir():
            return Plan(heading="Folder", blocked=f"{folder} is not a folder")
        options = self.shared_options(self.PREFIX)
        if not options["targets"]:
            return Plan(heading="Folder", blocked="no target keys chosen")
        limit = self.query_one(f"#{self.PREFIX}-limit", Input).value.strip()
        args = SimpleNamespace(
            folder=folder,
            source_key=self.source_key(self.PREFIX),
            song=None,
            skip_existing=self.query_one(f"#{self.PREFIX}-skip", Checkbox).value,
            limit=int(limit) if limit.isdigit() else None,
            targets=options["targets"],
            collective=options["collective"],
            minor=options["minor"],
            composer=options["composer"],
            subtitle=options["subtitle"],
            base_dir=options["base_dir"],
            piano_mode=options["piano_mode_all"],
            no_piano_mode=options["piano_mode_off"],
        )
        jobs, skipped = batch.build_jobs(args)
        if not jobs:
            return Plan(heading=f"Folder - {folder.name}",
                        blocked="nothing to do in there"
                                + (f" ({len(skipped)} skipped)" if skipped else ""))
        lines: list[object] = [folder_table(jobs)]
        for path, why in skipped:
            lines.append(Text(f"  -- skipping {path.name}: {why}", style="#7f8899"))
        stray = batch.other_key_folders(jobs, args.source_key)
        if stray:
            lines.append(Text(
                f"  !! some of these sit under {', '.join(stray)} yet will all be read "
                f"as {args.source_key} parts - is that the folder you meant?",
                style="bold #e8b13d"))
        versions = sum(len(job.plans) for job in jobs)
        return Plan(
            heading=f"Folder - {folder.name}",
            lines=lines,
            confirm=f"Produce {versions} version(s) of {len(jobs)} score(s)?",
            total=versions,
            payload=jobs,
        )

    def execute(self, plan: Plan, ctx: RunContext) -> bool:
        jobs: list[cli.Job] = plan.payload
        ms = MuseScore(log=ctx.log, settle=ctx.settle)
        ctx.step("waiting for MuseScore")
        ms.ensure_running()
        done, failures = batch.run_all(
            ms, jobs,
            log=ctx.log,
            warn=ctx.warn,
            stop_on_error=self.query_one(f"#{self.PREFIX}-stop-on-error", Checkbox).value,
            should_stop=ctx.should_stop,
            on_score=lambda n, total, job: ctx.step(f"score {n} of {total}: {job.name}"),
            on_pass=lambda n, total, version: ctx.advance(),
        )
        for job in done:
            ctx.log(job_table(job))
        if failures:
            ctx.warn(f"{len(failures)} score(s) failed:")
            for job, why in failures:
                ctx.warn(f"    {job.source.name}: {why}")
        return bool(done) and not failures and not any(j.problems for j in done)


# --- collect-parts ----------------------------------------------------------
class CollectPanel(ActionPanel):
    """The files touched lately, gathered into one folder per key."""

    PREFIX = "collect"
    takes_over = False

    def compose(self):
        yield Static(
            "Copies the .mscz and .pdf files changed inside a time window into "
            "one folder per key, flat - so Ctrl+A there picks up exactly one "
            "key's files to upload.",
            classes="blurb",
        )
        yield Field(
            "Window", Input(value="1h", id=f"{self.PREFIX}-window"),
            "1h · 90m · 2d · 1w · 1h30m · today · yesterday · all · 2026-08-21 09:00",
        )
        with Horizontal(classes="chips"):
            for window in ("1h", "3h", "today", "yesterday", "3d", "all"):
                yield Button(window, id=f"window-{window}", classes="chip",
                             compact=True)
        yield Checkbox("Open the folder when it is done", id=f"{self.PREFIX}-open")
        with Collapsible(title="More options", id=f"{self.PREFIX}-more"):
            yield Field("Library", Input(value=str(DEFAULT_BASE_DIR),
                                         id=f"{self.PREFIX}-base-dir"))
            yield Field("Collect into", Input(value=str(collect.DEFAULT_OUT_DIR),
                                              id=f"{self.PREFIX}-out"))
        yield buttons("Collect")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id and event.button.id.startswith("window-"):
            event.stop()
            self.query_one(f"#{self.PREFIX}-window", Input).value = (
                event.button.id.removeprefix("window-")
            )

    def plan(self) -> Plan:
        try:
            cutoff, label = collect.parse_window(
                self.query_one(f"#{self.PREFIX}-window", Input).value
            )
        except ValueError as exc:
            return Plan(heading="Collect", blocked=str(exc))
        root = pathlib.Path(self.query_one(f"#{self.PREFIX}-base-dir", Input).value.strip()
                            or DEFAULT_BASE_DIR)
        if not root.is_dir():
            return Plan(heading="Collect", blocked=f"{root} is not a folder")
        out_parent = pathlib.Path(self.query_one(f"#{self.PREFIX}-out", Input).value.strip()
                                  or collect.DEFAULT_OUT_DIR).resolve()
        found = collect.find_recent(
            root.resolve(), cutoff,
            skip=out_parent if out_parent.is_relative_to(root.resolve()) else None,
        )
        if not found:
            return Plan(heading=f"Collect - {label}",
                        blocked=f"nothing changed in that window ({label})")
        return Plan(
            heading=f"Collect - {label}",
            lines=[found_table(found, cutoff)],
            confirm=f"Copy {len(found)} file(s) into a new folder under {out_parent}?",
            total=len(found),
            payload=(found, out_parent, label),
        )

    def execute(self, plan: Plan, ctx: RunContext) -> bool:
        found, out_parent, label = plan.payload
        out_dir = collect.out_dir_for(out_parent, label)
        ctx.step(f"copying {len(found)} file(s)")
        copied, renamed = collect.copy_all(found, out_dir)
        for _ in range(copied):
            ctx.advance()
        ctx.log(Text(f"{copied} file(s) copied to {out_dir}", style="bold #5ec26a"))
        for note in renamed:
            ctx.warn(f"  ! renamed to avoid a clash: {note}")
        empty = [k for k in KEYS if not any(f.key == k for f in found)]
        if empty:
            ctx.log(Text(f"  (nothing for {', '.join(empty)})", style="#7f8899"))
        if self.query_one(f"#{self.PREFIX}-open", Checkbox).value:
            os.startfile(out_dir)
        return True


# --- tables -----------------------------------------------------------------
def _table(*columns: str) -> Table:
    table = Table(box=None, pad_edge=False, header_style="bold #7f8899", expand=False)
    for column in columns:
        table.add_column(column, overflow="fold")
    return table


def job_table(job: cli.Job) -> Table:
    """One row per version: what it will be called and where it lands."""
    table = _table("", "Key", "Tom", "Where")
    for version in job.plans:
        done = version.fifths is not None
        tom = version.tom or f"{key_name(version.predicted_fifths, job.minor)} (expected)"
        if version.problems:
            mark = Text("!!", style="bold #e2596b")
        elif done:
            mark = Text("ok", style="bold #5ec26a")
        else:
            mark = Text("->", style="#7f8899")
        table.add_row(mark, key_text(version.key), tom, str(version.mscz.parent))
        for problem in version.problems:
            table.add_row("", "", "", Text(f"- {problem}", style="#e2596b"))
    return table


def folder_table(jobs: list[cli.Job]) -> Table:
    table = _table("#", "Score", "Key", "Parts")
    for n, job in enumerate(jobs, 1):
        keys = Text("  ").join(key_text(version.key) for version in job.plans)
        table.add_row(
            str(n),
            job.name,
            f"{key_name(job.info.fifths, job.minor)} ({job.info.fifths:+d})",
            keys,
        )
    return table


def found_table(found: list[collect.Found], cutoff: datetime) -> Table:
    table = _table("Key", "Score", "Files", "Changed")
    for key in list(KEYS) + [collect.OTHER_DIR]:
        mine = [f for f in found if f.key == key]
        if not mine:
            continue
        stems = sorted({f.path.stem for f in mine}, key=score_file.fold_name)
        for n, stem in enumerate(stems):
            same = [f for f in mine if f.path.stem == stem]
            kinds = "+".join(sorted(f.path.suffix.lstrip(".") for f in same))
            when = max(f.changed for f in same).strftime("%d/%m %H:%M")
            table.add_row(key_text(key) if n == 0 else "", stem, kinds,
                          Text(when, style="#7f8899"))
    return table


# --- what MuseScore is showing ----------------------------------------------
def current_title() -> str | None:
    """MuseScore's window title, or None when it is not running."""
    try:
        wins = ui.main_windows()
    except Exception:
        return None
    return wins[0].title if wins else None
