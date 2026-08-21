"""Finding things on the score canvas by looking at the pixels.

MuseScore exposes no way to ask "where is the title text?", and the answer moves
with the zoom, the scroll position and how many texts the frame already holds.
So the canvas is read directly.  The page is the white block on the dark canvas;
the title frame is bounded above and below by its dashed border (a row that is
~40% mid-grey, unlike the page edge which is solid and the staff lines which are
black); and the frame texts are the black clusters between those two rows.

This is only ever used to decide *where to double-click*.  Whether a text exists
at all comes from the .mscx (see score_file), which cannot be misread.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pyautogui

from . import layout
from .ui import UiError
from .win32 import Win

DARK = 120  # ink
GRAY_LO, GRAY_HI = 140, 225  # dashed frame border
WHITE = 240  # paper


class FramesHidden(UiError):
    """View > Show > Frames is off, so the title frame cannot be located."""


@dataclass(frozen=True)
class Box:
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def center(self) -> tuple[int, int]:
        return ((self.x0 + self.x1) // 2, (self.y0 + self.y1) // 2)


@dataclass
class CanvasShot:
    origin: tuple[int, int]  # screen coords of canvas pixel (0, 0)
    gray: np.ndarray
    rgb: np.ndarray

    def screen(self, point: tuple[int, int]) -> tuple[int, int]:
        return (self.origin[0] + point[0], self.origin[1] + point[1])


def region_snapshot(win: Win) -> np.ndarray:
    """Greyscale pixels of a whole window, for change detection."""
    img = pyautogui.screenshot(region=(win.left, win.top, win.width, win.height))
    return np.asarray(img.convert("L")).astype(np.int16)


def rect_snapshot(win: Win, rect: tuple[int, int, int, int]) -> np.ndarray:
    """Greyscale pixels of one region inside a window, as (x, y, w, h)."""
    x, y, w, h = rect
    img = pyautogui.screenshot(region=(win.left + x, win.top + y, w, h))
    return np.asarray(img.convert("L")).astype(np.int16)


def regions_differ(before: np.ndarray, after: np.ndarray, pixels: int = 50) -> bool:
    if before.shape != after.shape:
        return True
    return int((np.abs(after - before) > 25).sum()) > pixels


# --- accent colour ---------------------------------------------------------
# MuseScore paints its default button and its ticked checkboxes in one saturated
# blue; nothing else on a dialog comes close.  That makes "where is the blue
# block" a reliable stand-in for reading the dialog, which Qt does not expose.
def window_rgb(win: Win) -> np.ndarray:
    img = pyautogui.screenshot(region=(win.left, win.top, win.width, win.height))
    return np.asarray(img.convert("RGB")).astype(np.int16)


def accent_mask(rgb: np.ndarray) -> np.ndarray:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (b > 110) & (b - r > 45) & (b - g > 25)


def accent_around(point: tuple[int, int], radius: int = 12) -> int:
    """How many accent-coloured pixels sit around a screen point.

    MuseScore highlights the selected word in its accent colour, so this says
    whether a double-click actually started editing a text.
    """
    size = 2 * radius + 1
    img = pyautogui.screenshot(region=(point[0] - radius, point[1] - radius, size, size))
    return int(accent_mask(np.asarray(img.convert("RGB")).astype(np.int16)).sum())


def light_around(point: tuple[int, int], radius: int = 7, threshold: int = 150) -> int:
    """How many light pixels sit around a screen point.

    Menus are dark and their tick marks light, so this reads whether a menu
    toggle is already on.
    """
    size = 2 * radius + 1
    img = pyautogui.screenshot(region=(point[0] - radius, point[1] - radius, size, size))
    gray = np.asarray(img.convert("L")).astype(np.int16)
    return int((gray > threshold).sum())


def ink_around(point: tuple[int, int], radius: int = 8, threshold: int = 150) -> int:
    """How many dark pixels sit around a screen point.

    Our plugin dialog is a QML window drawn in the light palette, so its ticked
    checkbox is a dark tick on white rather than a blue block: an empty box has
    no dark pixels at all, a ticked one about twenty.
    """
    size = 2 * radius + 1
    img = pyautogui.screenshot(region=(point[0] - radius, point[1] - radius, size, size))
    gray = np.asarray(img.convert("L")).astype(np.int16)
    return int((gray < threshold).sum())


def accent_button(win: Win) -> tuple[int, int] | None:
    """Centre of the accent-coloured button on a dialog, if it has one.

    Used for the "this file was last saved in MuseScore 3.x" notice, whose size
    and contents vary between variants but which always has exactly one blue
    button.  Thin blue things - a hyperlink, a checkbox tick - are excluded by
    demanding a block that is both tall and wide.
    """
    mask = accent_mask(window_rgb(win))
    rows = mask.sum(axis=1)
    bands = [b for b in _runs(rows > 40, max_gap=3) if b[1] - b[0] >= 14]
    if not bands:
        return None
    band = max(bands, key=lambda b: int(rows[b[0] : b[1] + 1].sum()))
    height = band[1] - band[0] + 1
    cols = mask[band[0] : band[1] + 1].sum(axis=0)
    runs = [r for r in _runs(cols > 0.5 * height, max_gap=6) if r[1] - r[0] >= 40]
    if not runs:
        return None
    run = max(runs, key=lambda r: r[1] - r[0])
    return (win.left + (run[0] + run[1]) // 2, win.top + (band[0] + band[1]) // 2)


def canvas_region(win: Win) -> tuple[int, int, int, int]:
    ins = layout.CANVAS_INSETS
    left = win.left + ins["left"]
    top = win.top + ins["top"]
    right = win.rect[2] - ins["right"]
    bottom = win.rect[3] - ins["bottom"]
    return (left, top, max(right - left, 1), max(bottom - top, 1))


def grab(win: Win) -> CanvasShot:
    x, y, w, h = canvas_region(win)
    img = pyautogui.screenshot(region=(x, y, w, h)).convert("RGB")
    rgb = np.asarray(img).astype(np.int16)
    gray = rgb.mean(axis=2)
    return CanvasShot(origin=(x, y), gray=gray, rgb=rgb)


def _runs(mask: np.ndarray, max_gap: int = 0) -> list[tuple[int, int]]:
    """Contiguous True runs, merging gaps of at most ``max_gap``."""
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    out = [[int(idx[0]), int(idx[0])]]
    for i in idx[1:]:
        if i - out[-1][1] <= max_gap + 1:
            out[-1][1] = int(i)
        else:
            out.append([int(i), int(i)])
    return [(a, b) for a, b in out]


def page_columns(shot: CanvasShot) -> tuple[int, int]:
    """Horizontal span of the leftmost page (page 1 once scrolled to the start)."""
    white = shot.gray >= WHITE
    col = white.sum(axis=0)
    if col.max() < 40:
        raise UiError("no page found on the score canvas (is a score open?)")
    wide = [r for r in _runs(col > 0.4 * col.max(), max_gap=2) if r[1] - r[0] >= 200]
    if not wide:
        raise UiError("could not make out a page on the score canvas")
    return wide[0]


def page_top_edge(shot: CanvasShot, page: tuple[int, int]) -> int | None:
    """Row of the page's own top border: solid grey across the full width."""
    sub = shot.gray[:, page[0] : page[1] + 1]
    pw = sub.shape[1]
    grayish = ((sub >= GRAY_LO) & (sub <= WHITE)).sum(axis=1)
    dark = (sub < DARK).sum(axis=1)
    for y in range(sub.shape[0]):
        if grayish[y] > 0.9 * pw and dark[y] < 0.02 * pw:
            return y
    return None


def frame_border_rows(shot: CanvasShot, page: tuple[int, int], start: int = 0) -> list[int]:
    """Rows holding the dashed border of a frame.

    What makes a frame border recognisable is that it is *dashed*: mid-grey for
    roughly half the width of the page, broken into dozens of short dashes.  A
    staff line drawn at a small zoom is mid-grey too, but nearly solid (a
    handful of long runs), and a line of text is grey in only a few per cent of
    the row.  Judging by the dashes rather than by "grey and no ink at all" also
    survives a composer or lyricist whose letters cross the border.
    """
    sub = shot.gray[:, page[0] : page[1] + 1]
    pw = sub.shape[1]
    grayish = (sub >= GRAY_LO) & (sub <= GRAY_HI)
    dark = (sub < DARK).sum(axis=1)
    hits = []
    for y in range(start, sub.shape[0]):
        if not 0.25 * pw <= grayish[y].sum() <= 0.65 * pw:
            continue
        if dark[y] > 0.20 * pw or len(_runs(grayish[y])) < 15:
            continue
        if hits and y - hits[-1] <= 2:  # the border is a couple of px thick
            continue
        hits.append(y)
    return hits


def first_staff_row(shot: CanvasShot, page: tuple[int, int], start: int = 0) -> int | None:
    """Row of the topmost staff line: black across most of the page."""
    sub = shot.gray[:, page[0] : page[1] + 1]
    pw = sub.shape[1]
    dark = (sub < DARK).sum(axis=1)
    # Paper shows between the staff lines; a row that is dark with no white at
    # all is canvas above/below the page, not a staff.
    white = (sub >= WHITE).sum(axis=1)
    for y in range(start, sub.shape[0]):
        if dark[y] > 0.55 * pw and white[y] > 0.05 * pw:
            return y
    return None


def header_band(shot: CanvasShot, page: tuple[int, int]) -> tuple[int, int] | None:
    """Rows between the title frame's dashed borders, or None if there is none.

    Never guesses: a band that reaches too far down would take the clef or the
    tempo marking for a frame text and edit *that*, so anything unclear is an
    error the caller has to hear about.
    """
    top_edge = page_top_edge(shot, page)
    start = (top_edge + 2) if top_edge is not None else 0
    staff = first_staff_row(shot, page, start=start)
    borders = [y for y in frame_border_rows(shot, page, start=start)
               if staff is None or y < staff]
    if len(borders) >= 2:
        # Composer and lyricist sit *across* the bottom border, so reach a few
        # rows past it - the tempo marking is much further down.
        return (max(borders[0] - 2, 0), borders[1] + 6)
    if staff is None:
        raise UiError("could not find the first staff line on page 1")
    # No border found.  Either the score has no title frame at all - and then
    # there is nothing above the staff but the clef - or frames are hidden and
    # locating a text would be guesswork.
    above = shot.gray[start : max(start + 1, staff - 18), page[0] : page[1] + 1]
    if above.size and float((above < DARK).mean()) > 0.002:
        raise FramesHidden(
            "there is text above the first staff but no dashed frame border in sight"
        )
    return None


def text_boxes(shot: CanvasShot, page: tuple[int, int], band: tuple[int, int]) -> list[Box]:
    """Ink clusters inside the band, grouped by line and then by gap."""
    y0, y1 = band
    sub = shot.gray[y0 : y1 + 1, page[0] : page[1] + 1] < DARK
    if sub.size == 0:
        return []
    boxes: list[Box] = []
    # Split lines on any blank row pair: the subtitle and the composer/lyricist
    # line are only ~2px apart and overlap horizontally, so merging rows more
    # eagerly than that would fuse them into one unusable cluster.
    for ry0, ry1 in _runs(sub.any(axis=1), max_gap=1):
        rows = sub[ry0 : ry1 + 1]
        for cx0, cx1 in _runs(rows.any(axis=0), max_gap=12):
            block = rows[:, cx0 : cx1 + 1]
            ys = np.flatnonzero(block.any(axis=1))
            if cx1 - cx0 < 4 or ys.max() - ys.min() < 3:
                continue  # a stray speck, not a line of text
            boxes.append(
                Box(
                    x0=page[0] + cx0,
                    y0=y0 + ry0 + int(ys.min()),
                    x1=page[0] + cx1,
                    y1=y0 + ry0 + int(ys.max()),
                )
            )
    return boxes


def ink_point(shot: CanvasShot, box: Box) -> tuple[int, int]:
    """A point inside a text box that is certainly on a glyph.

    The middle of the bounding box is not: a frame text of more than one line -
    the style of the piece above its key, a composer with an arranger under it -
    has a blank gap across its middle, and double-clicking there selects nothing
    at all, so the edit that followed would quietly go nowhere.  Aiming at the
    densest row of ink instead lands on a letter whatever shape the text has.
    """
    ink = shot.gray[box.y0 : box.y1 + 1, box.x0 : box.x1 + 1] < DARK
    rows = ink.sum(axis=1)
    if not rows.any():
        return box.center
    y = int(np.argmax(rows))
    xs = np.flatnonzero(ink[y])
    return (box.x0 + int(xs[xs.size // 2]), box.y0 + y)


def classify(boxes: list[Box], page: tuple[int, int]) -> dict[str, Box]:
    """Sort ink clusters into title / subtitle / composer / lyricist.

    Title and subtitle are centred, the composer sits against the right margin
    and the lyricist against the left one, which is exactly how MuseScore's
    default frame styles lay them out.
    """
    pl, pr = page
    pw = pr - pl + 1
    mid = pl + pw / 2
    found: dict[str, Box] = {}
    centered: list[Box] = []
    for box in sorted(boxes, key=lambda b: (b.y0, b.x0)):
        cx = (box.x0 + box.x1) / 2
        if abs(cx - mid) <= 0.10 * pw:
            centered.append(box)
        elif box.x0 - pl <= 0.14 * pw:
            found.setdefault("lyricist", box)
        elif pr - box.x1 <= 0.14 * pw:
            found.setdefault("composer", box)
    if centered:
        title = centered[0]
        found["title"] = title
        for box in centered[1:]:
            # A real subtitle is set in a visibly smaller font; a second cluster
            # as tall as the title is just the title wrapping onto a new line.
            if (box.y1 - box.y0) < 0.85 * (title.y1 - title.y0):
                found["subtitle"] = box
                break
    return found


def ensure_header_visible(win: Win, scrolls: int = 6) -> CanvasShot:
    """Scroll so the top of page 1 (and its title frame) is on screen."""
    shot = grab(win)
    for _ in range(scrolls):
        try:
            page = page_columns(shot)
        except UiError:
            page = None
        if page is not None:
            edge = page_top_edge(shot, page)
            if edge is not None and edge < 0.45 * shot.gray.shape[0]:
                return shot
        cx, cy = shot.screen((shot.gray.shape[1] // 2, shot.gray.shape[0] // 2))
        pyautogui.scroll(400, x=cx, y=cy)
        time.sleep(0.4)
        shot = grab(win)
    return shot


def find_frame_texts(win: Win) -> tuple[CanvasShot, dict[str, Box]]:
    shot = ensure_header_visible(win)
    page = page_columns(shot)
    band = header_band(shot, page)
    if band is None:
        return shot, {}  # no title frame yet: everything has to be added
    return shot, classify(text_boxes(shot, page, band), page)


def empty_canvas_point(win: Win) -> tuple[int, int]:
    """A spot inside the score view but off the paper, to give it focus."""
    shot = grab(win)
    try:
        page = page_columns(shot)
        x = max(6, page[0] - 30)
    except UiError:
        x = 20
    return shot.screen((x, shot.gray.shape[0] // 2))


def colored_note_pixels(win: Win) -> int:
    """How many strongly coloured pixels are on the page.

    The plugin's noteheads are the only saturated colour in these scores, so a
    non-trivial count is a cheap way to confirm the plugin actually ran.
    """
    shot = grab(win)
    try:
        page = page_columns(shot)
    except UiError:
        return 0
    sub = shot.rgb[:, page[0] : page[1] + 1, :]
    span = sub.max(axis=2) - sub.min(axis=2)
    return int((span > 40).sum())
