"""High-level MuseScore actions, each one a step of the manual workflow."""

from __future__ import annotations

import pathlib
import re
import time

from . import layout, score_view, ui, win32
from .music import Transposition
from .ui import UiError
from .win32 import Win

# Buttons of the native "file already exists" prompt, in whatever language
# Windows is running in ("&Sim" on this machine).
YES_BUTTON = re.compile(r"^&?(sim|yes|s[íi]|ja|oui|ok)$", re.I)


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
        deadline = time.monotonic() + timeout
        seen = ""
        while time.monotonic() < deadline:
            seen = self.title
            if seen == stem:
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

    # --- documents ---------------------------------------------------------
    def bind_active(self) -> Win:
        """Take over the score window that is in front right now.

        Everything happens in this one document: the score is edited, saved
        under one key, edited again, saved under the next.  Nothing is ever
        re-opened, so unsaved manual work reaches all three versions.
        """
        win = ui.main_window()
        if win.title.strip() == layout.WINDOWS["generic_dialog_title"]:
            raise UiError("no score is open in MuseScore")
        self._hwnd = win.hwnd
        self.log(f"  working on {win.title.lstrip('*')!r}")
        return ui.focus_window(win)

    # --- frame texts -------------------------------------------------------
    def frame_texts(self) -> tuple[score_view.CanvasShot, dict[str, score_view.Box]]:
        """Which of title/subtitle/composer/lyricist are on page 1, and where."""
        return score_view.find_frame_texts(self.focus())

    def set_frame_text(self, kind: str, text: str) -> None:
        """Replace the text if the score already has one, otherwise add it."""
        self.focus()
        self.escape()
        shot, boxes = self.frame_texts()
        if kind in boxes:
            self.log(f"  edit {kind}: {text!r}")
            ui.double_click(shot.screen(boxes[kind].center), settle=0.7)
            ui.paste_text(text)
            self.escape()
        else:
            self._add_frame_text(kind, text)

    def _add_frame_text(self, kind: str, text: str) -> None:
        self.log(f"  add {kind}: {text!r}")
        popup = ui.open_menu("add")
        sub = ui.open_submenu(popup, "add", "text")
        ui.click_menu_item(sub, "add_text", kind, settle=1.0)
        ui.paste_text(text)
        self.escape()

    # --- score operations --------------------------------------------------
    def _open_transpose(self) -> Win:
        self.focus()
        self.escape()
        popup = ui.open_menu("tools")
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
        popup = ui.open_menu("plugins")
        sub = ui.open_submenu(popup, "plugins", "composing_arranging")
        ui.click_menu_item(sub, "plugins_composing", "easy_colorful_notation", settle=1.0)
        dialog = ui.wait_dialog(layout.PLUGIN_DIALOG["title"])
        self.pause(0.5)
        if piano_mode:
            ui.click(ui.at(dialog, layout.PLUGIN_DIALOG["piano_mode"]), settle=0.3)
        ui.click(ui.at(dialog, layout.PLUGIN_DIALOG["run"]), settle=1.0)

        # The plugin walks the whole score, so wait for the colour to show up
        # rather than for a fixed time.
        deadline = time.monotonic() + 60.0
        after = before
        while time.monotonic() < deadline:
            after = score_view.colored_note_pixels(win)
            if after - before > 300:
                break
            time.sleep(1.0)
        ui.click(ui.at(dialog, layout.PLUGIN_DIALOG["close"]), settle=0.5)
        ui.wait_closed(dialog, timeout=20.0)
        if after - before <= 300:
            raise UiError(
                "the plugin ran but no coloured noteheads appeared "
                f"({before} -> {after} coloured pixels)"
            )
        self.log(f"    coloured pixels {before} -> {after}")

    # --- output ------------------------------------------------------------
    def save_as(self, path: pathlib.Path) -> None:
        self.log(f"  save as {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.focus()
        self.escape()
        popup = ui.open_menu("file")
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

    def export_pdf(self, path: pathlib.Path) -> None:
        self.log(f"  export {path.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.focus()
        self.escape()
        popup = ui.open_menu("file")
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
