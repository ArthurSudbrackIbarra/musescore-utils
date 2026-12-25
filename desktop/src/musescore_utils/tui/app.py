"""The terminal interface: three commands, one screen.

The app owns the screen, the log and the one worker thread that is allowed to
drive MuseScore; forms.py owns what each command asks for and does.  Everything
the automation prints comes back through hooks rather than stdout, so the run
reads as it happens without a line of it being captured or re-parsed.
"""

from __future__ import annotations

import asyncio
import threading
import time

import pyautogui
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.color import Gradient
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import (
    Button,
    Footer,
    Header,
    Label,
    Markdown,
    ProgressBar,
    RichLog,
    Static,
    TabbedContent,
    TabPane,
)

from .. import layout, score_file, ui
from ..ui import UiError
from .forms import (
    ActionPanel,
    CollectPanel,
    FolderPanel,
    OpenScorePanel,
    Plan,
    RunContext,
    current_title,
)

#: Brass and ink: the colours of the parts these tools make.
OFICINA = Theme(
    name="oficina",
    primary="#e8a33d",
    secondary="#3fb6a8",
    accent="#b58cf0",
    success="#5ec26a",
    warning="#e8b13d",
    error="#e2596b",
    foreground="#d7dce5",
    background="#0f1116",
    surface="#171a21",
    panel="#1f242e",
    dark=True,
    variables={
        "block-cursor-text-style": "none",
        "footer-key-foreground": "#e8a33d",
        "input-selection-background": "#e8a33d 35%",
    },
)

HELP = """\
### What the tabs do

**Open score** — the document MuseScore has open right now, unsaved edits and
all, saved out as one part per key. Nothing is re-opened between keys, so a
manual fix reaches every version.

**Folder** — the same routine over every `.mscz` under a folder, opened one
after another. Our own output is *not* skipped: that is how a folder of Bb parts
becomes the C ones.

**Collect** — copies whatever was touched in the last hour (or day, or since
09:00) into one folder per key, flat, ready to select and upload.

### While a run is going

Real clicks and real keystrokes go to MuseScore, so keep your hands off the
mouse. **Slam the pointer into a screen corner to abort** — pyautogui's failsafe
stops the run where it stands. *Stop* asks it to finish the score it is on and
go no further, so nothing is ever left half-written.

### Keys

`p` preview · `r` run · `s` stop · `1` `2` `3` tabs · `ctrl+l` clear the log ·
`f1` this · `ctrl+p` command palette (themes live in there) · `q` quit
"""


class StatusStrip(Horizontal):
    """Whether MuseScore is up, and what it has open."""

    def compose(self) -> ComposeResult:
        yield Label("", id="ms-state")
        yield Label("", id="ms-score")
        yield Label("", id="lib")

    def on_mount(self) -> None:
        self.refresh_state()
        self.set_interval(2.5, self.refresh_state)

    def refresh_state(self) -> None:
        title = current_title()
        state = self.query_one("#ms-state", Label)
        score = self.query_one("#ms-score", Label)
        if title is None:
            state.update(Text("○ MuseScore not running", style="#7f8899"))
            score.update(Text("it will be started when a run needs it", style="#7f8899"))
            return
        state.update(Text("● MuseScore", style="bold #5ec26a"))
        open_score = score_file.active_score(title)
        if open_score is None:
            score.update(Text("no score open", style="#e8b13d"))
        else:
            score.update(Text(open_score.name, style="bold #d7dce5"))


class ConfirmRun(ModalScreen[bool]):
    """The last word before the mouse stops being yours."""

    BINDINGS = [Binding("escape", "dismiss(False)", "Cancel")]

    def __init__(self, plan: Plan, takes_over: bool) -> None:
        super().__init__()
        self._plan = plan
        self._takes_over = takes_over

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(self._plan.heading, id="dialog-title")
            yield Label(self._plan.confirm, id="dialog-question")
            if self._takes_over:
                yield Static(
                    "MuseScore is driven with real clicks and keystrokes. Keep your "
                    "hands off the mouse and keyboard until it is done - slam the "
                    "pointer into a screen corner to abort.",
                    id="dialog-warning",
                )
            with Horizontal(id="dialog-buttons"):
                yield Button("Cancel", id="cancel")
                yield Button("Start", id="start", variant="success")

    def on_mount(self) -> None:
        self.query_one("#start", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "start")


class HelpScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("escape", "dismiss", "Close"),
        Binding("f1", "dismiss", "Close"),
        Binding("q", "dismiss", "Close"),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(id="help"):
            yield Markdown(HELP)
            yield Button("Close", id="close", variant="primary")

    def on_button_pressed(self) -> None:
        self.dismiss(None)


class PartsApp(App[None]):
    """make-parts, make-parts-batch and collect-parts, on one screen."""

    CSS_PATH = "app.tcss"
    TITLE = "musescore-utils"
    SUB_TITLE = "colour, transpose and file the parts"
    BINDINGS = [
        Binding("p", "preview", "Preview"),
        Binding("r", "run", "Run"),
        Binding("s", "stop", "Stop"),
        Binding("ctrl+l", "clear", "Clear log"),
        Binding("f1", "help", "Help"),
        Binding("q", "quit", "Quit"),
        Binding("1", "tab('open-score')", "Open score", show=False),
        Binding("2", "tab('folder')", "Folder", show=False),
        Binding("3", "tab('collect')", "Collect", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        #: asked to stop between scores.  Not _running / _stop: those names
        #: belong to Textual's MessagePump, and taking them means reading its
        #: state instead of ours.
        self._stop_asked = threading.Event()
        self._busy = False
        self._units_done = 0
        self._units_total = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield StatusStrip(id="status")
        with Horizontal(id="body"):
            with TabbedContent(id="tabs", initial="open-score"):
                with TabPane("Open score", id="open-score"):
                    yield OpenScorePanel()
                with TabPane("Folder", id="folder"):
                    yield FolderPanel()
                with TabPane("Collect", id="collect"):
                    yield CollectPanel()
            with Vertical(id="output"):
                yield RichLog(id="log", wrap=True, markup=False, min_width=24)
                with Horizontal(id="runbar"):
                    yield Label("idle", id="step")
                    yield ProgressBar(
                        total=100, id="progress", show_eta=True,
                        gradient=Gradient((0.0, "#e8a33d"), (1.0, "#5ec26a")),
                    )
        yield Footer()

    def on_mount(self) -> None:
        self.register_theme(OFICINA)
        self.theme = "oficina"
        self.query_one("#output").border_title = "plan and log"
        self.query_one("#tabs", TabbedContent).border_title = "what to do"
        self.query_one("#lib", Label).update(
            Text(str(score_file.DEFAULT_BASE_DIR), style="#7f8899")
        )
        self.query_one("#progress", ProgressBar).display = False
        applied = layout.load_overrides()
        self.say(Text("musescore-utils", style="bold #e8a33d"))
        self.say(Text("Pick what to do on the left, Preview to see the plan, Run to do "
                      "it. f1 for help.", style="#7f8899"))
        if applied:
            self.say(Text(f"layout overrides applied: {', '.join(applied)}",
                          style="#e8b13d"))

    # --- the panel in front ------------------------------------------------
    @property
    def panel(self) -> ActionPanel:
        active = self.query_one("#tabs", TabbedContent).active
        return self.query_one(f"#{active}").query_one(ActionPanel)

    # --- the log -----------------------------------------------------------
    def say(self, line: object) -> None:
        """Put one line - text or a Rich renderable - in the output pane."""
        self.query_one("#log", RichLog).write(
            Text(line, style=_style_for(line)) if isinstance(line, str) else line
        )

    def warn(self, line: str) -> None:
        self.query_one("#log", RichLog).write(Text(str(line), style="#e2596b"))

    def step(self, what: str) -> None:
        self.query_one("#step", Label).update(what)

    def advance(self) -> None:
        self._units_done += 1
        self.query_one("#progress", ProgressBar).update(progress=self._units_done)

    def action_clear(self) -> None:
        self.query_one("#log", RichLog).clear()

    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    def action_tab(self, tab: str) -> None:
        self.query_one("#tabs", TabbedContent).active = tab

    # --- preview and run ---------------------------------------------------
    async def action_preview(self) -> None:
        if self._busy:
            self.notify("wait for the run to finish", severity="warning")
            return
        await self._plan()

    async def _plan(self, quiet: bool = False) -> Plan | None:
        """Work out what would happen, and (unless quiet) show it."""
        panel = self.panel
        self.step("working out the plan")
        await asyncio.sleep(0.02)  # let that show before the reading starts
        try:
            plan = panel.plan()
        except Exception as exc:  # a bad path, an unreadable score
            self.step("idle")
            self.warn(f"cannot plan this: {exc}")
            self.notify(str(exc), title="No plan", severity="error")
            return None
        self.step("idle")
        if plan.blocked:
            self.say("")
            self.say(Text(plan.heading, style="bold #e2596b"))
            self.say(Text(f"  {plan.blocked}", style="#e8b13d"))
            self.notify(plan.blocked, title="Nothing to run", severity="warning")
            return None
        if not quiet:
            self.say("")
            self.say(Text(plan.heading, style="bold #e8a33d"))
            for line in plan.lines:
                self.say(line)
        return plan

    async def action_run(self) -> None:
        if self._busy:
            self.notify("a run is already going", severity="warning")
            return
        # Plan afresh: what runs has to be what the form says now, not what
        # the last Preview said.
        plan = await self._plan(quiet=True)
        if plan is None:
            return
        panel = self.panel

        def start(confirmed: bool | None) -> None:
            if confirmed:
                self._start(panel, plan)

        self.push_screen(ConfirmRun(plan, panel.takes_over), start)

    def action_stop(self) -> None:
        if not self._busy:
            return
        self._stop_asked.set()
        self.step("stopping after this score")
        self.warn("stop asked for - finishing the score in hand first")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        # The panels handle their own chips and stop those events there.
        if event.button.id == "preview":
            await self.action_preview()
        elif event.button.id == "run":
            await self.action_run()

    def _start(self, panel: ActionPanel, plan: Plan) -> None:
        self._busy = True
        self._stop_asked.clear()
        self._units_done = 0
        self._units_total = max(1, plan.total)
        bar = self.query_one("#progress", ProgressBar)
        bar.display = True
        bar.update(total=self._units_total, progress=0)
        self.say("")
        self.say(Text(f"running: {plan.confirm}", style="bold #3fb6a8"))
        self.refresh_bindings()
        self._work(panel, plan, panel.settle(panel.PREFIX))

    @work(thread=True, exclusive=True, group="run", exit_on_error=False)
    def _work(self, panel: ActionPanel, plan: Plan, settle: float) -> None:
        """The one place that is allowed to drive MuseScore."""
        ctx = RunContext(
            log=lambda line: self.call_from_thread(self.say, line),
            warn=lambda line: self.call_from_thread(self.warn, line),
            step=lambda what: self.call_from_thread(self.step, what),
            advance=lambda: self.call_from_thread(self.advance),
            should_stop=self._stop_asked.is_set,
            settle=settle,
        )
        # The automation types through the clipboard; give theirs back afterwards.
        clipboard = ui.read_clipboard()
        ok, why = False, ""
        try:
            if panel.takes_over:
                ctx.log("hands off the mouse and keyboard")
                for count in (3, 2, 1):
                    ctx.step(f"hands off the mouse - starting in {count}")
                    time.sleep(1)
            ok = panel.execute(plan, ctx)
        except pyautogui.FailSafeException:
            why = "aborted from the screen corner"
        except (UiError, TimeoutError) as exc:
            why = str(exc)
        except Exception as exc:  # noqa: BLE001 - nothing may take the app down
            why = f"{type(exc).__name__}: {exc}"
        finally:
            ui.restore_clipboard(clipboard)
            self.call_from_thread(self._finished, ok, why)

    def _finished(self, ok: bool, why: str) -> None:
        self._busy = False
        self.query_one("#progress", ProgressBar).display = False
        self.step("idle")
        self.refresh_bindings()
        if why:
            self.warn(f"stopped: {why}")
            if "corner" not in why:
                self.warn("Whatever was already saved is saved; in the open-score run "
                          "the document keeps the edits made so far, so Ctrl+Z in "
                          "MuseScore undoes what you do not want.")
            self.notify(why, title="Run stopped", severity="error", timeout=12)
        elif self._stop_asked.is_set():
            self.say(Text("stopped on request - what got as far as being saved is "
                          "saved", style="bold #e8b13d"))
            self.notify("Stopped", title="Run stopped", severity="warning", timeout=8)
        elif ok:
            self.say(Text("done, nothing to report", style="bold #5ec26a"))
            self.notify("Done", title="Run finished", timeout=6)
        else:
            self.say(Text("done, but with problems - see above", style="bold #e8b13d"))
            self.notify("Finished with problems", title="Run finished",
                        severity="warning", timeout=10)

    # A stray keystroke while MuseScore has the focus must not close the app or
    # start a second run on top of the first.
    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if self._busy and action in ("quit", "run", "preview"):
            return False
        if action == "stop" and not self._busy:
            return False
        return True


def _style_for(line: str) -> str:
    """Colour the automation's own lines by what they are saying."""
    if line.startswith("["):
        return "bold #5cc8f5"
    if line.lstrip().startswith("!!") or " failed" in line:
        return "#e2596b"
    if line.lstrip().startswith("!"):
        return "#e8b13d"
    if line.lstrip().startswith("ok"):
        return "#5ec26a"
    if line.lstrip().startswith("PROBLEMS"):
        return "bold #e2596b"
    if line.lstrip().startswith(("done", "Summary")):
        return "bold #d7dce5"
    return "#a8b0bd"
