"""Measured MuseScore 4 UI geometry.

Every coordinate here was measured on MuseScore Studio 4.6.5 / Windows 11 at
100% display scaling.  Nothing is measured against the *screen*: menu items are
offsets inside their own popup window and dialog controls are offsets inside
their own dialog window, both of which are located at run time through the Win32
API.  That keeps the numbers valid when windows move, and it means a MuseScore
update can only break the offsets, not the whole approach.

Anything in here can be overridden without touching the code, by writing the
same nested structure to ``%USERPROFILE%\\.musescore-utils\\layout.json``.
"""

from __future__ import annotations

import copy
import json
import os
import pathlib

# --- main window ------------------------------------------------------------
# Menu bar items, as offsets from the top-left corner of the main window.
MENUBAR = {
    "file": (25, 23),
    "edit": (59, 23),
    "view": (97, 23),
    "add": (137, 23),
    "format": (183, 23),
    "tools": (230, 23),
    "plugins": (279, 23),
    "help": (327, 23),
}

# Score canvas, as insets from the main window edges: the region that holds the
# pages (right of the palettes panel, below the toolbars, above the status bar).
CANVAS_INSETS = {"left": 308, "top": 145, "right": 8, "bottom": 40}

# --- menus -----------------------------------------------------------------
# Vertical offset of each item from the top of its own popup window.  The
# horizontal offset is not listed: any x inside the popup selects the row, so
# MENU_ITEM_DX is used for all of them.
MENU_ITEM_DX = 60
# Where a menu item's tick mark sits, for reading whether a toggle is on.
MENU_TICK_DX = 28

MENUS = {
    "file": {"save": 150, "save_as": 182, "export": 343, "open": 53, "close": 117},
    "add": {"text": 182},
    "view": {"show": 534},
    # View > Show, whose "Frames" is what draws the dashed border that frame
    # texts are located by.  A fresh MuseScore session starts with it off.
    "view_show": {"invisible": 18, "formatting": 51, "frames": 84, "page_margins": 117},
    "add_text": {"title": 21, "subtitle": 53, "composer": 85, "lyricist": 117},
    "tools": {"transpose": 21},
    "plugins": {"composing_arranging": 85},
    # The "Composing/arranging tools" submenu only lists enabled plugins of that
    # category; with just Easy Colorful Notation installed it holds one item.
    "plugins_composing": {"easy_colorful_notation": 30},
}

# --- dialogs ---------------------------------------------------------------
# Offsets from the top-left corner of the dialog window, unless the name says
# otherwise.  Buttons pinned to the bottom of a dialog are given as offsets
# from its bottom edge (negative y) so they survive a resize.
TRANSPOSE = {
    "size": (496, 625),
    "chromatically": (28, 52),
    "to_key": (40, 86),
    "to_key_combo": (144, 125),
    "closest": (260, 121),
    "by_interval": (40, 213),
    "interval_combo": (144, 252),
    "interval_up": (260, 249),
    "interval_down": (260, 275),
    "transpose_key_signatures": (40, 314),
    "transpose_chord_symbols": (40, 512),
    "accidentals_combo": (282, 543),
    "ok": (272, -34),
    "cancel": (410, -34),
}

# Index of every entry of the "By interval" dropdown.
INTERVAL_INDEX = {
    "Perfect unison": 0,
    "Augmented unison": 1,
    "Diminished second": 2,
    "Minor second": 3,
    "Major second": 4,
    "Augmented second": 5,
    "Diminished third": 6,
    "Minor third": 7,
    "Major third": 8,
    "Augmented third": 9,
    "Diminished fourth": 10,
    "Perfect fourth": 11,
    "Augmented fourth": 12,
    "Diminished fifth": 13,
    "Perfect fifth": 14,
    "Augmented fifth": 15,
    "Diminished sixth": 16,
    "Minor sixth": 17,
    "Major sixth": 18,
    "Augmented sixth": 19,
    "Diminished seventh": 20,
    "Minor seventh": 21,
    "Major seventh": 22,
    "Augmented seventh": 23,
    "Diminished octave": 24,
    "Perfect octave": 25,
}

# "Accidentals:" dropdown: 0 = "Single # and b only", 1 = "Use double # and b".
ACCIDENTALS_SINGLE_INDEX = 0

# The "To Key" dropdown lists 15 keys in fifths order, Cb major (index 0) to
# C# major (index 14), so C major - no accidentals - sits at index 7.
KEY_LIST_SIZE = 15
KEY_LIST_CENTER = 7

PLUGIN_DIALOG = {
    "title": "Easy Colorful Notation",
    "size": (476, 339),
    "piano_mode": (37, 136),
    # The plugin's own status line, "Ready." until it has run and then
    # "Done. N note(s) restyled".  Given as (x, y, w, h) inside the dialog; the
    # pointer never goes there, so a change in it means the plugin ran.
    "status": (20, 200, 300, 26),
    "close": (323, -36),
    "run": (411, -36),
}

EXPORT = {
    "size": (820, 459),
    "format_combo": (610, 128),
    "each_part_separate": (443, 263),
    "all_parts_combined": (443, 295),
    "export": (577, -47),
    "cancel": (721, -47),
}
EXPORT_FORMAT_PDF_INDEX = 0

# "How would you like to save?" chooser.  Given as fractions of the dialog
# because its size follows the translated text.
SAVE_CHOOSER = {
    "save_to_computer": (0.610, 0.783),
    "save_to_cloud": (0.133, 0.783),
    "dont_show_again": (0.043, 0.933),
}

# "Do you want to save changes ... before closing?" prompt.
SAVE_PROMPT = {
    "save": (0.304, 0.801),
    "dont_save": (0.567, 0.801),
    "cancel": (0.832, 0.801),
}

# --- window matching -------------------------------------------------------
WINDOWS = {
    "exe": r"musescore",
    "main_cls": r"QWindowIcon",
    "menu_popup_cls": r"QWindowToolSaveBits",
    "dropdown_cls": r"QWindowToolSaveBits|QWindowPopupDropShadow",
    "dialog_cls": r"QWindow(Icon)?$",
    "native_dialog_cls": r"^#32770$",
    "generic_dialog_title": "MuseScore Studio",
    # The startup splash is a plain window of the same class as a score window,
    # titled after the executable ("MuseScore4") rather than "MuseScore Studio"
    # or a score name.  It is up for the first few seconds of a launch.
    "splash_title": r"^MuseScore\s*\d*$",
}

# Where MuseScore is installed.  Empty means "go and look for it" (see
# app.musescore_exe); set it in layout.json, or in the MUSESCORE_EXE
# environment variable, if it lives somewhere unusual.
MUSESCORE_EXE = ""

_OVERRIDE_PATH = pathlib.Path(os.path.expanduser("~")) / ".musescore-utils" / "layout.json"


def _deep_update(dst: dict, src: dict) -> dict:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_update(dst[k], v)
        else:
            dst[k] = tuple(v) if isinstance(v, list) else v
    return dst


def load_overrides(path: pathlib.Path | None = None) -> list[str]:
    """Merge ``layout.json`` over the measured defaults. Returns applied keys."""
    path = path or _OVERRIDE_PATH
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    applied = []
    for name, value in data.items():
        key = name.upper()
        target = globals().get(key)
        if isinstance(target, dict) and isinstance(value, dict):
            _deep_update(target, value)
            applied.append(name)
        elif target is not None and isinstance(value, (int, float, str)):
            globals()[key] = value
            applied.append(name)
    return applied


def dump_defaults() -> str:
    return json.dumps(
        {
            "menubar": copy.deepcopy(MENUBAR),
            "canvas_insets": copy.deepcopy(CANVAS_INSETS),
            "menus": copy.deepcopy(MENUS),
            "transpose": copy.deepcopy(TRANSPOSE),
            "musescore_exe": MUSESCORE_EXE,
            "key_list_size": KEY_LIST_SIZE,
            "key_list_center": KEY_LIST_CENTER,
            "plugin_dialog": copy.deepcopy(PLUGIN_DIALOG),
            "export": copy.deepcopy(EXPORT),
            "save_chooser": copy.deepcopy(SAVE_CHOOSER),
            "save_prompt": copy.deepcopy(SAVE_PROMPT),
        },
        indent=2,
        ensure_ascii=False,
    )
