"""Thin ctypes wrapper around the Win32 window APIs.

pygetwindow can only match on window titles, and MuseScore titles its main
window after the open score ("deu-samba-...", with a leading "*" when dirty),
so we need to match on the owning executable instead.  Dialogs (Transpose,
Export, the plugin dialog) and the native file dialogs are all real top-level
windows, so they can be found and waited for here too.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import re
import time
from dataclasses import dataclass

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SPI_GETWORKAREA = 0x0030
SW_MAXIMIZE = 3
SW_RESTORE = 9

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def ensure_dpi_aware() -> None:
    """Make this process per-monitor DPI aware.

    Without it Windows lies about coordinates on scaled displays, and the
    screenshot pixels stop lining up with the mouse coordinates.
    """
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


@dataclass(frozen=True)
class Win:
    hwnd: int
    title: str
    cls: str
    exe: str
    pid: int
    rect: tuple[int, int, int, int]  # left, top, right, bottom

    @property
    def left(self) -> int:
        return self.rect[0]

    @property
    def top(self) -> int:
        return self.rect[1]

    @property
    def width(self) -> int:
        return self.rect[2] - self.rect[0]

    @property
    def height(self) -> int:
        return self.rect[3] - self.rect[1]

    def frac(self, fx: float, fy: float) -> tuple[int, int]:
        """A screen point from a fractional position inside this window."""
        return (round(self.left + fx * self.width), round(self.top + fy * self.height))


def _text(hwnd: int) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 2)
    user32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def _cls(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


_exe_cache: dict[int, str] = {}


def _exe(pid: int) -> str:
    if pid in _exe_cache:
        return _exe_cache[pid]
    name = ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if h:
        try:
            size = wt.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                name = buf.value
        finally:
            kernel32.CloseHandle(h)
    _exe_cache[pid] = name
    return name


def enum_windows(visible_only: bool = True) -> list[Win]:
    out: list[Win] = []

    def cb(hwnd, _lparam):
        if visible_only and not user32.IsWindowVisible(hwnd):
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out.append(
            Win(
                hwnd=hwnd,
                title=_text(hwnd),
                cls=_cls(hwnd),
                exe=_exe(pid.value),
                pid=pid.value,
                rect=_rect(hwnd),
            )
        )
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def find_windows(
    *,
    title: str | None = None,
    title_regex: str | None = None,
    cls_regex: str | None = None,
    exe_regex: str | None = None,
    min_size: tuple[int, int] | None = None,
    visible_only: bool = True,
) -> list[Win]:
    res = []
    for w in enum_windows(visible_only=visible_only):
        if title is not None and w.title != title:
            continue
        if title_regex is not None and not re.search(title_regex, w.title, re.I):
            continue
        if cls_regex is not None and not re.search(cls_regex, w.cls, re.I):
            continue
        if exe_regex is not None and not re.search(exe_regex, w.exe, re.I):
            continue
        if min_size is not None and (w.width < min_size[0] or w.height < min_size[1]):
            continue
        res.append(w)
    return res


def wait_for_window(timeout: float = 10.0, poll: float = 0.15, **kw) -> Win:
    """Wait until a window matching the ``find_windows`` filters shows up."""
    deadline = time.monotonic() + timeout
    last: list[Win] = []
    while time.monotonic() < deadline:
        last = find_windows(**kw)
        if last:
            return last[0]
        time.sleep(poll)
    raise TimeoutError(f"no window matched {kw} within {timeout}s")


def wait_for_window_gone(hwnd: int, timeout: float = 10.0, poll: float = 0.15) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
            return
        time.sleep(poll)
    raise TimeoutError(f"window {hwnd} still open after {timeout}s")


def foreground() -> int:
    return user32.GetForegroundWindow()


def work_area() -> tuple[int, int, int, int]:
    """The primary screen minus the taskbar: what a maximised window covers."""
    r = wt.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(r), 0)
    return (r.left, r.top, r.right, r.bottom)


def covers_work_area(win: "Win") -> bool:
    """Is this window really maximised over the whole work area?

    IsZoomed() is not enough: MuseScore can restore a saved geometry that
    Windows still calls zoomed while the window sits 16px off, and then its
    reported rect no longer lines up with where its content is drawn - every
    offset measured from the corner lands in the wrong place.
    """
    left, top, right, bottom = work_area()
    return (win.rect[0] <= left and win.rect[1] <= top
            and win.rect[2] >= right and win.rect[3] >= bottom)


def remaximize(hwnd: int) -> None:
    """Force a real maximise, even from a bogus already-zoomed state."""
    user32.ShowWindow(hwnd, SW_RESTORE)
    time.sleep(0.4)
    user32.ShowWindow(hwnd, SW_MAXIMIZE)


def activate(hwnd: int) -> None:
    """Bring a window to the front, working around SetForegroundWindow rules."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    if user32.SetForegroundWindow(hwnd):
        return
    # Foreground lock workaround: borrow the input queue of the current
    # foreground window, then try again.
    fg = user32.GetForegroundWindow()
    tid_fg = user32.GetWindowThreadProcessId(fg, None)
    tid_me = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(tid_me, tid_fg, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        user32.AttachThreadInput(tid_me, tid_fg, False)



ENUMCHILDPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


@dataclass(frozen=True)
class Child:
    hwnd: int
    cls: str
    text: str
    ctrl_id: int
    rect: tuple[int, int, int, int]

    @property
    def center(self) -> tuple[int, int]:
        return ((self.rect[0] + self.rect[2]) // 2, (self.rect[1] + self.rect[3]) // 2)


def enum_children(hwnd: int) -> list[Child]:
    """Controls of a native dialog, so its buttons can be found by name/id."""
    out: list[Child] = []

    def cb(child, _lparam):
        out.append(
            Child(
                hwnd=child,
                cls=_cls(child),
                text=_text(child),
                ctrl_id=user32.GetDlgCtrlID(child),
                rect=_rect(child),
            )
        )
        return True

    user32.EnumChildWindows(hwnd, ENUMCHILDPROC(cb), 0)
    return out
