#!/usr/bin/env python3
"""Xflash Diagnostics - Direct Root & PyInstaller Entry Point.

Usage:
  python3 run.py                  # Launches standalone Desktop app window
  python3 run.py --port 8080      # Launches Desktop app on custom port
  python3 run.py serve            # Starts local web dashboard server
  python3 run.py tui              # Launches interactive Terminal UI
  python3 run.py auto --portable  # Runs hands-free USB auto-scan
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Automatically inject src into sys.path
_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

# Prevent AttributeError inside Windows --noconsole PyInstaller bundles where stdio handles are None
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from xflash.cli import main

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        args = ["desktop"]
    elif args[0].startswith("--port") or args[0].startswith("-p") or args[0] in ("--portable", "--no-browser", "--auto"):
        args = ["desktop"] + args

    sys.exit(main(args))
