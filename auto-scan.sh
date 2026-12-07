#!/usr/bin/env bash
# ============================================================================
# Xflash - Pre-Installed USB Auto-Scan Launcher (All Major Linux Distros)
# ============================================================================
# Runs a non-destructive full hardware inspection from USB, saves HTML & JSON
# reports into xflash_reports/, saves session to xflash_data/, and prints
# clear buyer direction + next actions.
# ============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$SCRIPT_DIR/run-portable.sh" --auto "$@"
