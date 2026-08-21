"""High-level MuseScore actions, each one a step of the manual workflow."""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import time

from . import layout, score_view, ui, win32
from .music import Transposition
from .ui import UiError
from .win32 import Win

# Buttons of the native "file already exists" prompt, in whatever language
# Windows is running in ("&Sim" on this machine).
YES_BUTTON = re.compile(r"^&?(sim|yes|s[íi]|ja|oui|ok)$", re.I)


def musescore_exe() -> pathlib.Path | None:
    """Where MuseScore is installed, so a run can start it itself.

    Set MUSESCORE_EXE (environment or layout.json) to say outright; otherwise
    the usual install roots are searched and the highest-numbered MuseScore
    found wins, so "MuseScore 4" beats a leftover "MuseScore 3".
    """
    named = os.environ.get("MUSESCORE_EXE") or layout.MUSESCORE_EXE
    if named:
        path = pathlib.Path(os.path.expandvars(named))
        return path if path.is_file() else None
    roots = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"),
    ]
    found: list[pathlib.Path] = []
    for root in filter(None, roots):
        found += pathlib.Path(root).glob("MuseScore*/bin/MuseScore*.exe")
    return max(found, key=lambda path: path.parts) if found else None


class MuseScore:
    """Drives one MuseScore score window.

    MuseScore 4 can have several score windows, all maximised on top of each
    other, so the one being worked on is pinned down by handle (bind_active)
    and re-activated before anything is clicked or screenshotted.
    """

    def __init__(self, log=print, settle: float = 1.0):
        self.log = log
        self.settle = settle  # multiplier for the "wait for the UI" pauses
        self._hwnd: int | None = None

    # --- basics ------------------------------------------------------------
    def pause(self, seconds: float) -> None:
        time.sleep(seconds * self.settle)

    @property
    def window(self) -> Win:
        wins = ui.main_windows()
        if not wins:
            raise UiError("MuseScore does not seem to be running (no score window found)")
        if self._hwnd is not None:
            for win in wins:
                if win.hwnd == self._hwnd:
                    return win
            self._hwnd = None
        return wins[0]

    @property
    def title(self) -> str:
        return self.window.title.lstrip("*").strip()

    def focus(self) -> Win:
        return ui.focus_window(self.window)

    def ensure_maximized(self) -> Win:
        """Maximise the window we work on; every offset here assumes it.

        The menu bar and the canvas are addressed as offsets from the window's
        own corner, and a restored window has a title bar where a maximised one
        does not - so a windowed MuseScore would put every click ~30px off.
        """
        win = self.window
        if not win32.covers_work_area(win):
            self.log("  maximising the score window (the coordinates assume it)")
            win32.remaximize(win.hwnd)
            self.pause(1.2)
            win = self.window
            if not win32.covers_work_area(win):
                raise UiError(
                    f"the MuseScore window {win.rect} does not cover the screen "
                    f"{win32.work_area()}; maximise it and run again"
                )
        return ui.focus_window(win)

    def escape(self, times: int = 2) -> None:
        ui.escape_menus()
        ui.press(*(["escape"] * times))

    def focus_score_view(self) -> None:
        """Click an empty spot of the canvas so score shortcuts reach the score."""
        win = self.focus()
        ui.click(score_view.empty_canvas_point(win), settle=0.2)

    def select_all(self) -> None:
        self.focus_score_view()
        ui.press("ctrl+a", settle=0.4)

    def wait_title(self, stem: str, timeout: float = 30.0) -> None:
        """Wait for the window to be titled after ``stem``.

        MuseScore names the window after the open file, dropping the extension
        for its own files but keeping it for one it had to convert, so both
        spellings count.
        """
        wanted = {stem, f"{stem}.mscz"}
        deadline = time.monotonic() + timeout
        seen = ""
        while time.monotonic() < deadline:
            seen = self.title
            if seen in wanted:
                return
            time.sleep(0.25)
        raise UiError(f"MuseScore still shows {seen!r} instead of {stem!r}")

    def require_no_modal(self, timeout: float = 60.0) -> None:
        """Wait out any generic MuseScore dialog (update nag, error, prompt)."""
        dialog = ui.find_modal(layout.WINDOWS["generic_dialog_title"])
        if dialog is None:
            return
        self.log(
            f"  ! a MuseScore dialog is open ({dialog.width}x{dialog.height}); "
            "please dismiss it - waiting..."
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if ui.find_modal(layout.WINDOWS["generic_dialog_title"]) is None:
                return
            time.sleep(1.0)
        raise UiError("a MuseScore dialog stayed open; aborting")

    @staticmethod
    def _closed(hwnd: int, timeout: float) -> bool:
        try:
            win32.wait_for_window_gone(hwnd, timeout=timeout)
            return True
        except TimeoutError:
            return False

    def dismiss_notice(self, timeout: float = 15.0) -> bool:
        """Click through the "this file was last saved in MuseScore 3.x" notice.

        Opening an old score pops it up, in one of several sizes depending on
        how much MuseScore has to say.  Qt draws its controls itself, so there
        is nothing to enumerate - but the OK button is the one accent-coloured
        thing on it, which is enough to find it.  That is preferred over just
        pressing Enter because the bigger variant also offers a "Watch video"
        button, and only the blue one is certainly the right one.

        The window can exist for a second or two before it paints anything, so
        the button is waited for rather than demanded straight away.  Only ever
        called right after opening a file, so no other kind of dialog can be
        caught by it.
        """
        dialog = ui.find_modal(layout.WINDOWS["generic_dialog_title"], min_size=(300, 200))
        if dialog is None:
            return False
        self.log(f"  dismiss the version notice ({dialog.width}x{dialog.height})")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            point = score_view.accent_button(dialog)
            if point is not None:
                self.log(f"    its OK button is at {point}")
                ui.click(point, settle=1.0)
                if self._closed(dialog.hwnd, 5.0):
                    return True
                break  # it painted and was clicked, but stayed: try the keyboard
            if not win32.find_windows(exe_regex=layout.WINDOWS["exe"], title=dialog.title,
                                      cls_regex=layout.WINDOWS["dialog_cls"],
                                      min_size=(300, 200)):
                return True  # it went away on its own
            time.sleep(0.5)  # still painting

        win32.activate(dialog.hwnd)
        time.sleep(0.4)
        ui.press("enter", settle=1.0)  # Enter activates the default button
        if self._closed(dialog.hwnd, 5.0):
            return True
        raise UiError(
            f"could not dismiss the {dialog.width}x{dialog.height} MuseScore notice; "
            "dismiss it by hand (its 'Don't ask again' box stops it coming back)"
        )

    def ensure_running(self, timeout: float = 120.0) -> Win:
        """Start MuseScore if it is not up, and wait for a window of it.

        It comes up on its start centre with no score open, which is all the
        batch runner needs - it opens its own files.  Whatever MuseScore chooses
        to restore of the last session is left alone.
        """
        wins = ui.main_windows()
        if wins:
            return wins[0]
        exe = musescore_exe()
        if exe is None:
            raise UiError(
                "MuseScore is not running, and I cannot find it to start it; "
                "set MUSESCORE_EXE to the full path of MuseScore4.exe"
            )
        self.log(f"  MuseScore is not running; starting {exe}")
        subprocess.Popen([str(exe)], close_fds=True)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            wins = ui.main_windows()
            if wins:
                hwnd = wins[0].hwnd
                self.pause(3.0)  # let it finish painting and restoring itself
                for fresh in ui.main_windows():
                    if fresh.hwnd == hwnd:
                        self.log(f"    up as {fresh.title!r}")
                        return fresh
                continue  # that window went away again; keep waiting
            time.sleep(1.0)
        raise UiError(f"{exe.name} did not open a window within {timeout:.0f}s")

    # --- documents ---------------------------------------------------------
    def open_score(self, path: pathlib.Path) -> Win:
        """Open a file and work on it from now on.

        Used by the batch runner; the single-score flow binds whatever is
        already in front instead (bind_active).
        """
        self.log(f"  open {path.name}")
        self.focus()
        self.escape()
        popup = ui.open_menu("file", win=self.window)
        ui.click_menu_item(popup, "file", "open", settle=1.0)
        native = ui.native_dialog(r".", timeout=20.0)
        ui.submit_path(native, str(path))

        # A converted MuseScore 3 file keeps its extension in the window title.
        wanted = {path.stem, path.name}
        deadline = time.monotonic() + 120.0
        while time.monotonic() < deadline:
            if self.dismiss_notice():
                continue  # the load only carries on once the notice is gone
            for win in ui.main_windows():
                if win.title.lstrip("*").strip() in wanted:
                    self._hwnd = win.hwnd
                    return self.ensure_maximized()
            time.sleep(0.5)
        raise UiError(f"{path.name} did not open in MuseScore")

    def close_document(self, expect: set[str] | None = None) -> None:
        """Close the document we are working on, so a batch does not pile up.

        ``expect`` lists the titles this document may legitimately have by now
        (the file we opened, or any of the names we saved it as).  Anything else
        means the binding slipped onto another window - very possibly a score
        the user is working on - and then nothing gets closed.

        Everything wanted has been saved by now, so an unexpected "save
        changes?" prompt is answered with *Don't save*: the target files are
        already written and the score's own file must stay untouched.
        """
        title = self.title
        if expect is not None and {title, title.removesuffix(".mscz")}.isdisjoint(expect):
            self.log(f"  ! not closing {title!r}: it is not the document we opened")
            self._hwnd = None
            return
        self.log(f"  close {title!r}")
        self.focus()
        self.escape()
        popup = ui.open_menu("file", win=self.window)
        ui.click_menu_item(popup, "file", "close", settle=1.5)
        prompt = ui.find_modal(layout.WINDOWS["generic_dialog_title"], min_size=(400, 150))
        if prompt is not None:
            self.log("  ! MuseScore asked about unsaved changes; answering 'don't save'")
            ui.click(ui.frac(prompt, layout.SAVE_PROMPT["dont_save"]), settle=1.0)
        self._hwnd = None

    def bind_active(self) -> Win:
        """Take over the score window that is in front right now.

        Everything happens in this one document: the score is edited, saved
        under one key, edited again, saved under the next.  Nothing is ever
        re-opened, so unsaved manual work reaches all three versions.
        """
        win = ui.main_window()
        if win.title.strip() == layout.WINDOWS["generic_dialog_title"]:
            raise UiError(
                "no score is open in MuseScore - open the one you want the parts "
                "of, or use make-parts-batch, which opens files itself"
            )
        self._hwnd = win.hwnd
        self.log(f"  working on {win.title.lstrip('*')!r}")
        return self.ensure_maximized()

    # --- frame texts -------------------------------------------------------
    def frame_texts(self) -> tuple[score_view.CanvasShot, dict[str, score_view.Box]]:
        """Which of title/subtitle/composer/lyricist are on page 1, and where."""
        try:
            return score_view.find_frame_texts(self.focus())
        except score_view.FramesHidden:
            # Without the dashed border there is no telling a title from a tempo
            # marking, so turn the border on and look again.
            if not self.show_frames():
                raise
            return score_view.find_frame_texts(self.focus())

    def show_frames(self) -> bool:
        """Turn on View > Show > Frames, unless it is on already.

        A MuseScore session that was just started has it off, and the dashed
        frame border is how every frame text here is found.  The tick beside the
        menu item says whether it is on, so this never turns it back off.
        """
        popup = ui.open_menu("view", win=self.window)
        sub = ui.open_submenu(popup, "view", "show")
        point = ui.menu_item_point(sub, "view_show", "frames")
        ui.park_pointer(sub)
        if score_view.light_around((sub.left + layout.MENU_TICK_DX, point[1])) > 12:
            ui.escape_menus()
            return False  # already on; something else is wrong
        self.log("  turning on View > Show > Frames")
        ui.click(point, settle=0.8)
        ui.escape_menus()
        self.pause(0.5)
        return True

    def set_frame_text(self, kind: str, text: str) -> None:
        """Replace the text if the score already has one, otherwise add it."""
        self.focus()
        self.escape()
        shot, boxes = self.frame_texts()
        if kind in boxes:
            self.log(f"  edit {kind}: {text!r}")
            self._edit_frame_text(kind, shot.screen(score_view.ink_point(shot, boxes[kind])), text)
        else:
            self._add_frame_text(kind, text)

    def _edit_frame_text(self, kind: str, point: tuple[int, int], text: str) -> None:
        """Double-click a text on the page and replace all of it.

        MuseScore only starts editing when the click lands on the text itself,
        and it says so by highlighting the word it selected.  Without checking
        that, a click that missed would leave Ctrl+A selecting the whole score
        and Ctrl+V doing nothing at all - the old text silently kept.
        """
        for attempt in (1, 2):
            quiet = score_view.accent_around(point)
            ui.double_click(point, settle=0.7)
            if score_view.accent_around(point) - quiet > 25:
                ui.paste_text(text)  # Ctrl+A takes every line of it, not just one
                self.escape()
                return
            self.log(f"    the double-click at {point} did not start editing; retrying")
            self.escape()
        raise UiError(f"could not start editing the {kind} at {point}")

    def _add_frame_text(self, kind: str, text: str) -> None:
        """Create a frame text through Add > Text, and check it took.

        The menu item can be ignored - and then the paste goes to the score
        instead, leaving the old text in place and the pass carrying on as if
        all were well.  So the page is looked at again afterwards.
        """
        self.log(f"  add {kind}: {text!r}")
        popup = ui.open_menu("add", win=self.window)
        sub = ui.open_submenu(popup, "add", "text")
        ui.click_menu_item(sub, "add_text", kind, settle=1.0)
        self.pause(0.5)  # the new text has to be in edit mode before pasting
        ui.paste_text(text)
        self.escape()
        if kind not in self.frame_texts()[1]:
            raise UiError(f"Add > Text > {kind} did not put anything on the page")

    # --- score operations --------------------------------------------------
    def _open_transpose(self) -> Win:
        self.focus()
        self.escape()
        popup = ui.open_menu("tools", win=self.window)
        ui.click_menu_item(popup, "tools", "transpose", settle=0.8)
        return ui.wait_dialog("Transpose")

    def read_key_fifths(self) -> int:
        """Read the score's current key off the Transpose dialog.

        The "To Key" dropdown always opens on the score's own key, and its 15
        entries run Cb..C# in fifths order.  Its text cannot be read without
        OCR, but the popup opens with the current entry highlighted, so pressing
        Up until the popup stops changing counts exactly how far the selection
        was from the top - that count is the entry's index.  Nothing is
        committed: the popup is dismissed with Escape and the dialog cancelled.
        """
        dialog = self._open_transpose()
        try:
            ui.click(ui.at(dialog, layout.TRANSPOSE["to_key"]), settle=0.3)
            popup = ui.open_dropdown(ui.at(dialog, layout.TRANSPOSE["to_key_combo"]))
            ui.park_pointer(popup)
            index = self._count_to_end(popup, "up")
            below = self._count_to_end(popup, "down")
            ui.press("escape", settle=0.4)
            size = below + 1
            if size != layout.KEY_LIST_SIZE:
                raise UiError(
                    f"the To Key dropdown showed {size} entries, expected "
                    f"{layout.KEY_LIST_SIZE}; cannot read the key from it"
                )
            fifths = index - layout.KEY_LIST_CENTER
            self.log(f"  key on screen: {index=} -> {fifths:+d} fifths")
            return fifths
        finally:
            ui.click(ui.at(dialog, layout.TRANSPOSE["cancel"]), settle=0.5)
            ui.wait_closed(dialog, timeout=20.0)

    @staticmethod
    def _count_to_end(popup: Win, key: str, limit: int = 25) -> int:
        """How many presses of ``key`` the highlight can still move."""
        before = score_view.region_snapshot(popup)
        moves = 0
        for _ in range(limit):
            ui.press(key, settle=0.1)
            after = score_view.region_snapshot(popup)
            if not score_view.regions_differ(before, after):
                return moves
            moves += 1
            before = after
        raise UiError(f"the dropdown never stopped scrolling {key}wards")

    def transpose(self, transposition: Transposition) -> None:
        self.log(f"  transpose {transposition}")
        self.select_all()
        dialog = self._open_transpose()
        ui.click(ui.at(dialog, layout.TRANSPOSE["by_interval"]), settle=0.3)
        ui.select_in_dropdown(
            ui.at(dialog, layout.TRANSPOSE["interval_combo"]), transposition.interval_index
        )
        ui.click(ui.at(dialog, layout.TRANSPOSE[f"interval_{transposition.direction}"]))
        ui.select_in_dropdown(
            ui.at(dialog, layout.TRANSPOSE["accidentals_combo"]), layout.ACCIDENTALS_SINGLE_INDEX
        )
        ui.click(ui.at(dialog, layout.TRANSPOSE["ok"]), settle=0.5)
        ui.wait_closed(dialog, timeout=60.0)
        self.pause(1.0)
        self.escape()  # drop the select-all, or every note stays drawn blue

    def run_plugin(self, piano_mode: bool = False) -> None:
        self.log(f"  run plugin (piano mode: {'on' if piano_mode else 'off'})")
        win = self.focus()
        self.escape()
        self.pause(0.5)
        before = score_view.colored_note_pixels(win)
        popup = ui.open_menu("plugins", win=self.window)
        sub = ui.open_submenu(popup, "plugins", "composing_arranging")
        ui.click_menu_item(sub, "plugins_composing", "easy_colorful_notation", settle=1.0)
        dialog = ui.wait_dialog(layout.PLUGIN_DIALOG["title"])
        self.pause(0.5)
        self.set_checkbox(dialog, layout.PLUGIN_DIALOG["piano_mode"], piano_mode, "piano mode")

        # What says the plugin ran is its own status line turning from "Ready."
        # into "Done. N note(s) restyled".  Counting coloured pixels on the page
        # cannot: a score that was already coloured barely changes, since
        # transposed notes keep their old colour until the plugin recolours them.
        status = layout.PLUGIN_DIALOG["status"]
        idle = score_view.rect_snapshot(dialog, status)
        ui.click(ui.at(dialog, layout.PLUGIN_DIALOG["run"]), settle=1.0)
        deadline = time.monotonic() + 90.0
        ran = False
        while time.monotonic() < deadline:
            if score_view.regions_differ(idle, score_view.rect_snapshot(dialog, status), pixels=8):
                ran = True
                break
            time.sleep(0.5)
        after = score_view.colored_note_pixels(win)
        ui.click(ui.at(dialog, layout.PLUGIN_DIALOG["close"]), settle=0.5)
        ui.wait_closed(dialog, timeout=20.0)
        if not ran:
            raise UiError("the plugin's Run button did nothing: its status line never changed")
        self.log(f"    coloured pixels {before} -> {after}")

    def set_checkbox(self, dialog: Win, offset: tuple[int, int], wanted: bool,
                     label: str) -> None:
        """Tick or untick a checkbox, reading its state instead of assuming it.

        A ticked box has a dark tick in it and an empty one has nothing at all,
        which is worth checking rather than assuming, because a plugin dialog
        can come back up remembering what was ticked the time before.
        """
        point = ui.at(dialog, offset)
        for _ in range(2):
            ticked = score_view.ink_around(point) > 8
            if ticked == wanted:
                return
            ui.click(point, settle=0.4)
        raise UiError(f"could not turn {label} {'on' if wanted else 'off'}")

    # --- output ------------------------------------------------------------
    def save_as(self, path: pathlib.Path) -> None:
        self.log(f"  save as {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.focus()
        self.escape()
        popup = ui.open_menu("file", win=self.window)
        ui.click_menu_item(popup, "file", "save_as", settle=1.0)

        # Either the cloud/computer chooser or the file dialog shows up.
        deadline = time.monotonic() + 20.0
        native = None
        while time.monotonic() < deadline:
            native = ui.find_modal(cls_regex=layout.WINDOWS["native_dialog_cls"])
            if native is not None:
                break
            chooser = ui.find_modal(
                layout.WINDOWS["generic_dialog_title"], min_size=(600, 400)
            )
            if chooser is not None:
                ui.click(ui.frac(chooser, layout.SAVE_CHOOSER["save_to_computer"]), settle=1.0)
            time.sleep(0.4)
        if native is None:
            raise UiError("the Save score dialog never appeared")

        stamp = time.time()
        ui.submit_path(native, str(path))
        self._confirm_overwrite(native)
        self.wait_title(path.stem, timeout=60.0)
        self._wait_for_file(path, after=stamp)

    def save(self, path: pathlib.Path) -> None:
        """Save the document where it already lives (File > Save).

        Only for a document that has been saved once already - which after
        save_as it has - so no file dialog comes up.
        """
        self.log(f"  save {path.name}")
        self.focus()
        self.escape()
        stamp = time.time()
        popup = ui.open_menu("file", win=self.window)
        ui.click_menu_item(popup, "file", "save", settle=1.0)
        self._wait_for_file(path, after=stamp, timeout=60.0)

    def export_pdf(self, path: pathlib.Path) -> None:
        self.log(f"  export {path.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.focus()
        self.escape()
        popup = ui.open_menu("file", win=self.window)
        ui.click_menu_item(popup, "file", "export", settle=1.0)
        dialog = ui.wait_dialog("Export", min_size=(600, 300))
        ui.select_in_dropdown(
            ui.at(dialog, layout.EXPORT["format_combo"]), layout.EXPORT_FORMAT_PDF_INDEX
        )
        ui.click(ui.at(dialog, layout.EXPORT["all_parts_combined"]), settle=0.3)
        ui.click(ui.at(dialog, layout.EXPORT["export"]), settle=1.0)
        native = ui.native_dialog(r".", timeout=20.0)
        stamp = time.time()
        ui.submit_path(native, str(path))
        self._confirm_overwrite(native)
        self._wait_for_file(path, after=stamp, timeout=90.0)
        try:
            ui.wait_closed(dialog, timeout=30.0)
        except TimeoutError:
            self.log("  ! the Export dialog stayed open; closing it")
            ui.click(ui.at(dialog, layout.EXPORT["cancel"]), settle=0.5)

    def _confirm_overwrite(self, file_dialog: Win) -> None:
        """Answer the native "file already exists - replace it?" prompt.

        Its default button is *No*, so pressing Enter would quietly bounce back
        to the file dialog; the Yes button has to be clicked by name.
        """
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            dialogs = win32.find_windows(
                exe_regex=layout.WINDOWS["exe"],
                cls_regex=layout.WINDOWS["native_dialog_cls"],
            )
            if not any(d.hwnd == file_dialog.hwnd for d in dialogs):
                return  # the file dialog closed: nothing was in the way
            prompts = [d for d in dialogs if d.hwnd != file_dialog.hwnd]
            if prompts:
                buttons = [c for c in win32.enum_children(prompts[0].hwnd) if c.cls == "Button"]
                if not buttons:
                    raise UiError(f"cannot answer the {prompts[0].title!r} prompt")
                yes = next((b for b in buttons if YES_BUTTON.match(b.text.strip())), buttons[0])
                self.log(f"    replacing the existing file ({yes.text.replace('&', '')})")
                ui.click(yes.center, settle=1.0)
                return
            time.sleep(0.25)

    def _wait_for_file(self, path: pathlib.Path, after: float, timeout: float = 60.0) -> None:
        """Wait for a *fresh* file: mtime matters, since we often overwrite."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if path.exists() and path.stat().st_size > 1024 and path.stat().st_mtime >= after - 2:
                return
            time.sleep(0.5)
        raise UiError(f"{path} was not written")
