"""Top-level PyInstaller entry script (avoids relative import issues when frozen)."""

import os
import sys

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

from olx_parser.launcher import main  # noqa: E402


if __name__ == "__main__":
    main()
