#!/bin/sh
# ============================================================================
# Xflash - Pre-Installed USB Auto-Scan Launcher (Linux and macOS)
# ============================================================================
# Runs a non-destructive full hardware inspection from USB, saves HTML & JSON
# reports into xflash_reports/, saves session to xflash_data/, and prints
# clear buyer direction + next actions.
# ============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec sh "$SCRIPT_DIR/run-portable.sh" --auto "$@"
