#!/usr/bin/env bash
# ============================================================================
# Xflash Laptop Diagnostics - Zero-Trace USB Portable Launcher (Linux)
# ============================================================================
# Compatible with: Ubuntu, Debian, Arch Linux, Fedora, openSUSE, Pop!_OS, Mint, Alpine
# Runs directly from USB drive with zero installation and zero disk trace.
# All inspection histories and HTML reports are written to this USB drive.
# Supports: --auto (pre-installed USB auto-scan), tui, scan, serve, --lite
# ============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$SCRIPT_DIR/src:$SCRIPT_DIR:$PYTHONPATH"
export XFLASH_PORTABLE=1

# 0. Prefer standalone Linux binary if bundled on the USB stick
BIN_EXE=""
if [ -x "$SCRIPT_DIR/xflash-linux-x86_64" ]; then
    BIN_EXE="$SCRIPT_DIR/xflash-linux-x86_64"
fi

if [ -n "$BIN_EXE" ]; then
    if [ "${1:-}" = "--auto" ] || [ "${1:-}" = "auto" ] || [ "${1:-}" = "auto-scan" ]; then
        shift
        exec "$BIN_EXE" auto --portable "$@"
    fi
    if [ $# -gt 0 ]; then
        exec "$BIN_EXE" --portable "$@"
    fi
    exec "$BIN_EXE" desktop --portable
fi

# 1. Detect Python 3 runtime (bundled USB runtime first, then virtualenv, then system)
PYTHON_BIN=""
if [ -x "$SCRIPT_DIR/python/bin/python3" ]; then
    PYTHON_BIN="$SCRIPT_DIR/python/bin/python3"
elif [ -x "$SCRIPT_DIR/runtime/bin/python3" ]; then
    PYTHON_BIN="$SCRIPT_DIR/runtime/bin/python3"
elif [ -x "$SCRIPT_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python"
elif [ -x "$SCRIPT_DIR/venv/bin/python" ]; then
    PYTHON_BIN="$SCRIPT_DIR/venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
fi

if [ -z "$PYTHON_BIN" ]; then
    echo "============================================================================" >&2
    echo "[ERROR] Python 3.10+ is required to run Xflash Laptop Diagnostics." >&2
    echo "Please install Python using your distribution package manager:" >&2
    echo "  Ubuntu/Debian:  sudo apt install python3" >&2
    echo "  Arch Linux:     sudo pacman -S python" >&2
    echo "  Fedora/RHEL:    sudo dnf install python3" >&2
    echo "  openSUSE:       sudo zypper install python3" >&2
    echo "  Alpine Linux:   sudo apk add python3" >&2
    echo "============================================================================" >&2
    exit 1
fi

if [ "${1:-}" = "--auto" ] || [ "${1:-}" = "auto" ] || [ "${1:-}" = "auto-scan" ]; then
    shift
    exec "$PYTHON_BIN" -m xflash.cli auto --portable "$@"
fi

if [ $# -gt 0 ]; then
    case "$1" in
        desktop|app|gui|tui|scan|inspect|check|analyze|serve|--version|-V|--help|-h)
            exec "$PYTHON_BIN" -m xflash.cli --portable "$@"
            ;;
    esac
fi

echo "[Xflash] Starting zero-trace portable desktop diagnostics from USB..."
echo "[Xflash] Reports directory: $SCRIPT_DIR/xflash_reports/"
echo "[Xflash] SQLite database:   $SCRIPT_DIR/xflash_data/inspections.sqlite3"

exec "$PYTHON_BIN" -m xflash.cli desktop --portable "$@"
