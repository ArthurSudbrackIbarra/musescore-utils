"""Low-level input primitives: clicks, menus, dropdowns, dialogs, typing.

Two rules keep this reliable:

* Never click a screen coordinate that was not derived from a window found at
  run time (main window, popup, dialog).
* Never *type* user text.  Song titles carry accents and the output paths live
  under "Documentos\\Partituras", so everything goes through the clipboard.
"""

from __future__ import annotations

import re
import time

import pyautogui
import pyperclip

from . import layout, win32
from .win32 import Win

pyautogui.PAUSE = 0.08
pyautogui.FAILSAFE = True  # slam the pointer into a screen corner to abort


class UiError(RuntimeError):
    pass


# --- geometry --------------------------------------------------------------
def at(win: Win, offset: tuple[int, int]) -> tuple[int, int]:
    """Offset inside a window; negative means "from the right/bottom edge"."""
    dx, dy = offset
    x = win.left + dx if dx >= 0 else win.rect[2] + dx
    y = win.top + dy if dy >= 0 else win.rect[3] + dy
    return (x, y)


def frac(win: Win, offset: tuple[float, float]) -> tuple[int, int]:
    return win.frac(offset[0], offset[1])


# --- input -----------------------------------------------------------------
def click(point: tuple[int, int], settle: float = 0.25) -> None:
    pyautogui.click(point[0], point[1])
    time.sleep(settle)


def hover(point: tuple[int, int], settle: float = 0.6) -> None:
    pyautogui.moveTo(point[0], point[1])
    time.sleep(settle)


def double_click(point: tuple[int, int], settle: float = 0.5) -> None:
    pyautogui.doubleClick(point[0], point[1])
    time.sleep(settle)


def press(*keys: str, settle: float = 0.15) -> None:
    for key in keys:
        if "+" in key:
            pyautogui.hotkey(*key.split("+"))
        else:
            pyautogui.press(key)
        time.sleep(settle)


def paste_text(text: str, replace_all: bool = True, settle: float = 0.35) -> None:
    """Put ``text`` in the focused editor via the clipboard.

    A text with newlines in it comes out as several lines - that is how the
    lyricist gets the style of the piece above the key.
    """
    pyperclip.copy(text)
    time.sleep(0.12)
    if replace_all:
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.12)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(settle)


def read_clipboard() -> str:
    try:
        return pyperclip.paste()
    except Exception:
        return ""


def restore_clipboard(text: str) -> None:
    try:
        pyperclip.copy(text)
    except Exception:
        pass


# --- windows ---------------------------------------------------------------
def main_windows() -> list[Win]:
    """Every score window, front-most first.

    MuseScore 4 gives each score its own window, so there can be several; the
    caller has to know which one it is working with (see MuseScore.bind).
    """
    wins = win32.find_windows(
        exe_regex=layout.WINDOWS["exe"],
        cls_regex=layout.WINDOWS["main_cls"],
        min_size=(600, 400),
    )
    wins = [w for w in wins if w.title != "Transpose"]
    # Skip MuseScore's startup splash: same class and big enough to pass for a
    # score window, but nothing on it can be clicked.
    wins = [w for w in wins if not re.match(layout.WINDOWS["splash_title"], w.title.strip())]
    # MuseScore's start centre carries the same class as a score window; keep it
    # last so a real score always wins.
    return sorted(wins, key=lambda w: w.title == layout.WINDOWS["generic_dialog_title"])


def main_window() -> Win:
    wins = main_windows()
    if not wins:
        raise UiError("MuseScore does not seem to be running (no score window found)")
    return wins[0]


def focus_window(win: Win) -> Win:
    if win32.foreground() != win.hwnd:
        win32.activate(win.hwnd)
        time.sleep(0.5)
        fresh = [w for w in main_windows() if w.hwnd == win.hwnd]
        return fresh[0] if fresh else win
    return win


def focus_main() -> Win:
    return focus_window(main_window())


def wait_dialog(
    title: str | None = None,
    *,
    title_regex: str | None = None,
    cls_regex: str | None = None,
    min_size: tuple[int, int] | None = None,
    timeout: float = 15.0,
) -> Win:
    return win32.wait_for_window(
        timeout=timeout,
        exe_regex=layout.WINDOWS["exe"],
        title=title,
        title_regex=title_regex,
        cls_regex=cls_regex or layout.WINDOWS["dialog_cls"],
        min_size=min_size,
    )


def find_modal(
    title: str | None = None,
    *,
    title_regex: str | None = None,
    cls_regex: str | None = None,
    min_size: tuple[int, int] | None = None,
) -> Win | None:
    """Find a dialog, never returning a score window or the start centre.

    MuseScore's own windows share both the class and (for the start centre) the
    title of its message dialogs, so they have to be excluded by handle.
    """
    known = {w.hwnd for w in main_windows()}
    hits = [
        w
        for w in win32.find_windows(
            exe_regex=layout.WINDOWS["exe"],
            title=title,
            title_regex=title_regex,
            cls_regex=cls_regex or layout.WINDOWS["dialog_cls"],
            min_size=min_size,
        )
        if w.hwnd not in known
    ]
    return hits[0] if hits else None


def wait_closed(win: Win, timeout: float = 20.0) -> None:
    win32.wait_for_window_gone(win.hwnd, timeout=timeout)


def popups(cls_regex: str | None = None) -> list[Win]:
    return win32.find_windows(
        exe_regex=layout.WINDOWS["exe"],
        cls_regex=cls_regex or layout.WINDOWS["menu_popup_cls"],
    )


# --- menus -----------------------------------------------------------------
def open_menu(name: str, timeout: float = 5.0, win: Win | None = None) -> Win:
    """Click a menu-bar item and return its popup window.

    ``win`` says *which* score window's menu bar to use; without it the
    front-most one is taken, which is only safe when there is just one.
    """
    win = focus_window(win) if win is not None else focus_main()
    before = {w.hwnd for w in popups()}
    click(at(win, layout.MENUBAR[name]), settle=0.2)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        fresh = [w for w in popups() if w.hwnd not in before]
        if fresh:
            return max(fresh, key=lambda w: w.width * w.height)
        time.sleep(0.1)
    raise UiError(f"the {name!r} menu did not open")


def menu_item_point(popup: Win, menu: str, item: str) -> tuple[int, int]:
    dy = layout.MENUS[menu][item]
    return (popup.left + layout.MENU_ITEM_DX, popup.top + dy)


def click_menu_item(popup: Win, menu: str, item: str, settle: float = 0.5) -> None:
    click(menu_item_point(popup, menu, item), settle=settle)


def open_submenu(popup: Win, menu: str, item: str, timeout: float = 5.0) -> Win:
    """Hover a submenu parent (clicking one can dismiss the menu) and wait."""
    before = {w.hwnd for w in popups()}
    hover(menu_item_point(popup, menu, item), settle=0.5)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        fresh = [w for w in popups() if w.hwnd not in before]
        if fresh:
            return max(fresh, key=lambda w: w.width * w.height)
        time.sleep(0.1)
    raise UiError(f"the {item!r} submenu did not open")


def escape_menus(times: int = 3) -> None:
    for _ in range(times):
        if not popups():
            return
        press("escape", settle=0.2)


# --- dropdowns -------------------------------------------------------------
def open_dropdown(point: tuple[int, int], timeout: float = 5.0) -> Win:
    """Click a MuseScore dropdown and return its popup window."""
    before = {w.hwnd for w in popups(layout.WINDOWS["dropdown_cls"])}
    click(point, settle=0.3)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        fresh = [w for w in popups(layout.WINDOWS["dropdown_cls"]) if w.hwnd not in before]
        if fresh:
            return max(fresh, key=lambda w: w.width * w.height)
        time.sleep(0.1)
    raise UiError(f"dropdown at {point} did not open")


def select_in_dropdown(point: tuple[int, int], index: int, timeout: float = 5.0) -> None:
    """Open a MuseScore dropdown and pick an entry by position.

    The popup is placed relative to the current selection, so its item
    coordinates are not predictable; keyboard navigation is.  Home jumps to the
    first entry, so ``index`` presses of Down land on the wanted one regardless
    of what was selected before.
    """
    open_dropdown(point, timeout=timeout)
    press("home")
    for _ in range(index):
        press("down", settle=0.06)
    press("enter", settle=0.3)


def park_pointer(away_from: Win) -> None:
    """Move the pointer off a popup, so hover highlighting cannot be mistaken
    for the selection highlight."""
    pyautogui.moveTo(max(away_from.left - 120, 5), away_from.top + 20)
    time.sleep(0.3)


# --- native file dialogs ---------------------------------------------------
def native_dialog(title_regex: str, timeout: float = 20.0) -> Win:
    return win32.wait_for_window(
        timeout=timeout,
        exe_regex=layout.WINDOWS["exe"],
        title_regex=title_regex,
        cls_regex=layout.WINDOWS["native_dialog_cls"],
    )


def submit_path(dialog: Win, path: str, settle: float = 0.5) -> None:
    """Type a full path into a Windows save/open dialog and accept it.

    The file-name field owns the focus when these dialogs open, and it accepts a
    full path, so this needs no coordinates at all.
    """
    win32.activate(dialog.hwnd)
    time.sleep(0.3)
    paste_text(path, replace_all=True, settle=settle)
    press("enter", settle=0.6)
