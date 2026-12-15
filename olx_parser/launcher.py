"""Executable launcher for OLX.ua Listing Parser (.exe and standalone runs).

Behavior:
- Invoked with no arguments (e.g. double-clicked in Windows Explorer): starts the
  local Web UI on an available localhost port and opens the default browser.
- Invoked with CLI arguments (e.g. `olx-ua-parser.exe search --query iphone`):
  delegates directly to the Typer CLI.
"""

from __future__ import annotations

import multiprocessing
import os
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

from olx_parser.cli import app as cli_app
from olx_parser.web.app import create_app


def _configure_utf8_stdio() -> None:
    """Ensure Windows consoles can print Ukrainian Cyrillic output without cp1252 errors."""
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _find_available_port(host: str = "127.0.0.1", start_port: int = 8000, max_tries: int = 25) -> int:
    for port in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    return start_port


def _open_browser_when_ready(url: str, delay_seconds: float = 1.2) -> None:
    def _worker() -> None:
        time.sleep(delay_seconds)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()


def launch_web_ui(host: str = "127.0.0.1", port: int | None = None, open_browser: bool = True) -> None:
    chosen_port = port or _find_available_port(host=host, start_port=8000)
    url = f"http://{host}:{chosen_port}"
    print("=" * 62)
    print("  OLX.ua Listing Parser")
    print(f"  Web UI: {url}")
    print("  Tip: Pass --help in a terminal to use the CLI directly.")
    print("  Press Ctrl+C (or close this window) to stop.")
    print("=" * 62, flush=True)

    if open_browser:
        _open_browser_when_ready(url)

    web_app = create_app()
    uvicorn.run(web_app, host=host, port=chosen_port, log_level="warning")


def main(argv: list[str] | None = None) -> None:
    multiprocessing.freeze_support()
    _configure_utf8_stdio()
    args = list(sys.argv[1:] if argv is None else argv)

    if not args:
        try:
            launch_web_ui()
        except KeyboardInterrupt:
            print("\nShutting down OLX.ua Listing Parser.")
        except Exception as exc:  # pragma: no cover - interactive double-click safety net
            print(f"\nError starting OLX.ua Listing Parser: {exc}", file=sys.stderr)
            if getattr(sys, "frozen", False) and sys.stdin and sys.stdin.isatty():
                input("Press Enter to exit...")
            raise
        return

    cli_app(prog_name="olx-ua-parser")


if __name__ == "__main__":
    main()
