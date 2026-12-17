#!/bin/sh
# Xflash portable launcher for Linux and macOS.
set -eu
root=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
export XFLASH_PORTABLE_DIR="$root" XFLASH_PORTABLE=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$root/src:$root${PYTHONPATH:+:$PYTHONPATH}"
cd "$root"

case "${1:-}" in
    --auto|auto|auto-scan) shift; set -- auto --portable "$@" ;;
    "") set -- desktop --portable ;;
    *) set -- --portable "$@" ;;
esac

# A Linux ELF executable cannot run on macOS, ARM or a musl-only host.
if [ -z "${XFLASH_PYTHON:-}" ] && [ "$(uname -s)" = Linux ] &&
   [ "$(uname -m)" = x86_64 ] && [ -x "$root/xflash-linux-x86_64" ] &&
   [ -e /lib64/ld-linux-x86-64.so.2 ] &&
   "$root/xflash-linux-x86_64" --version >/dev/null 2>&1; then
    exec "$root/xflash-linux-x86_64" "$@"
fi

for runtime in "${XFLASH_PYTHON:-}" "$root/python/bin/python3" "$root/runtime/bin/python3" \
    "$root/.venv/bin/python" "$root/venv/bin/python" python3 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
    if [ -n "$runtime" ] && command -v "$runtime" >/dev/null 2>&1 &&
       "$runtime" -c 'import sys, sqlite3; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
        exec "$runtime" -m xflash.cli "$@"
    fi
done
echo "Xflash requires Python 3.10+ with SQLite. Set XFLASH_PYTHON to a compatible interpreter." >&2
exit 1
