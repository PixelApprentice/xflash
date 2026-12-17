#!/bin/sh
# ============================================================================
# Xflash Laptop Diagnostics - Linux and macOS Quick Launcher
# ============================================================================
# Check before you pay · Zero-install standalone USB launcher
# ============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec sh "$SCRIPT_DIR/run-portable.sh" "$@"
