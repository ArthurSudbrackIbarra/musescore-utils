"""musescore-tui: all three commands behind one terminal interface.

    musescore-tui           # in this terminal
    musescore-tui --web     # in a browser, served from this machine

The browser is only the screen: the app, and so the MuseScore it drives, still
runs here.
"""

from __future__ import annotations

import argparse
import shutil
import sys

from .. import layout, win32
from .app import PartsApp

__all__ = ["PartsApp", "main"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="musescore-tui",
        description="Make the parts, restyle a folder of scores and gather what "
                    "was made, from one screen.",
    )
    p.add_argument("--web", action="store_true",
                   help="serve the interface in a browser instead of this terminal")
    p.add_argument("--host", default="localhost", help="with --web (default: localhost)")
    p.add_argument("--port", type=int, default=8000, help="with --web (default: 8000)")
    return p.parse_args(argv)


def serve(host: str, port: int) -> int:
    """Run the app behind textual-serve, so a browser can be the screen."""
    try:
        from textual_serve.server import Server
    except ImportError:
        print("error: serving in a browser needs textual-serve:\n"
              "  uv sync --extra web", file=sys.stderr)
        return 2
    # The served app is started as its own process, so hand the server a command
    # that runs this same interface - the installed script, or this module.
    command = "musescore-tui" if shutil.which("musescore-tui") else (
        f'"{sys.executable}" -m musescore_utils.tui'
    )
    print(f"serving musescore-utils on http://{host}:{port} - the automation still "
          f"runs on this machine")
    Server(command, host=host, port=port, title="musescore-utils").serve()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # Every coordinate the automation uses is a physical pixel, so this has to be
    # settled before anything measures a window.
    win32.ensure_dpi_aware()
    layout.load_overrides()
    if args.web:
        return serve(args.host, args.port)
    PartsApp().run()
    return 0
