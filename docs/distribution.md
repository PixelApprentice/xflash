# Distribution & Offline Hosting Guide

This document describes how **Xflash** (`xflash` CLI and `xflash tui`) is packaged, hosted, and executed across **npm (`npx`)**, **PyPI / Python native tools**, **GitHub Releases standalone binaries**, and **portable USB kits**, while preserving strict offline-first guarantees.

---

## Platform prerequisites

Use the [platform matrix](platform-matrix.md) for evidence and current limitations. The common runtime is Python 3.10+ with SQLite. macOS runs from the source folder, Python package or npm bridge. A Mac app bundle is not provided. Use `sh run-portable.sh` on macOS and Linux, including extracted USB archives without execute permissions. Set `XFLASH_PYTHON` to select a compatible interpreter. Portable mode needs writable space for saved sessions.

Wheel and source builds use a fresh staging folder, excluding earlier build outputs. Install the development package `build` to generate both formats. Without it, the release script falls back to building just the wheel with pip.

## 1. Architecture Overview

Xflash separates the pure-Python diagnostic core (`src/xflash/`) from its distribution channels:

| Channel | Package / Artifact | Host Requirements | Offline Runtime Guarantee |
| :--- | :--- | :--- | :--- |
| **npm / npx** | `@pixelapprentice/xflash` (`distribution/npm/`) | Node.js 16+ & Python 3.10+ | Zero `node_modules`; bundles `xflash` in `python/` |
| **PyPI / pipx / uvx** | `xflash` (`dist/*.whl`, `dist/*.tar.gz`) | Python 3.10+ | Zero third-party Python runtime dependencies |
| **GitHub Releases** | `xflash-linux-x86_64`, `xflash-windows-x86_64.exe` | None (zero-Python PyInstaller) | Single-file executable; zero host installation |
| **ZipApp** | `xflash.pyz` | Python 3.10+ | Single-file stdlib compressed Python archive |
| **Portable USB Kit** | `xflash-usb-portable.zip` | A compatible executable or Python 3.10+ with SQLite | Portable storage in `xflash_data/` & `xflash_reports/` |

---

## 2. How `npx @pixelapprentice/xflash` Works Under the Hood

The npm package `@pixelapprentice/xflash` lives in `distribution/npm/` and contains **zero npm dependencies**:

1. **Bundled Python Payload (`python/xflash/`):**  
   At package/release time, `tools/sync_npm_package.py` copies the clean `src/xflash/` tree (excluding `__pycache__`, `*.pyc`, `*.sqlite3`, and `tests/`) into `distribution/npm/python/xflash/` and synchronizes `version` from `pyproject.toml` into `distribution/npm/package.json`.
2. **Pure-Stdlib Node Launcher (`bin/xflash.js`):**  
   Uses only built-in Node.js modules (`child_process`, `fs`, `path`, `os`). When invoked via `npx @pixelapprentice/xflash` or `xflash` (after `npm i -g`):
   - Probes for a compatible **Python 3.10+** interpreter:
     - Optional override: `XFLASH_PYTHON` environment variable.
     - Windows: `py -3`, `python3`, `python`, `%LOCALAPPDATA%\Programs\Python\Python3*\python.exe`, and `%ProgramFiles%\Python3*\python.exe`.
     - Linux and macOS: `python3`, `python3.14`–`python3.10` (for LTS distros with side-by-side Python installs), and `python`.
   - Prepends the bundled `python/` directory to `PYTHONPATH`, sets `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, and `PYTHONDONTWRITEBYTECODE=1` (avoiding `.pyc` writes in cached directories).
   - Spawns `python -m xflash <args>` with `stdio: 'inherit'` so ANSI truecolor, 256-color SSH/tmux, half-block pixel sprites, and raw terminal keystrokes (`termios` on Linux and macOS, `msvcrt` on Windows) work natively.
   - Forwards `SIGINT` and `SIGTERM` and propagates the exact child exit code (`0` clean, `1` high-risk/critical findings, `2` CLI usage/input error, `127` Python 3.10+ missing).
3. **Missing Python Guidance:**  
   If no Python 3.10+ interpreter is detected, `bin/xflash.js` prints OS-specific installation instructions plus a direct link to the zero-Python standalone binaries on GitHub Releases.

---

## 3. Local Development & Verification

### Verify Python Wheel & Sdist Packaging
```bash
python3 tools/package_release.py
unzip -l dist/xflash-*.whl
```
- Confirms wheel size is `< 1 MB` (about 312 KB for the platform preview), `xflash/tui/*`, `xflash/collectors/*`, and `xflash/web/static/*` are present, and `tests/`, `research/`, `xflash_data/`, and `*.sqlite3` are absent.

### Test the npm Wrapper Locally
```bash
# 1. Stage Python payload & sync version
python3 tools/sync_npm_package.py

# 2. Run automated Node bridge tests (Node 16+)
cd distribution/npm
npm test

# 3. Inspect tarball contents and run offline via npx
npm pack --dry-run
npx --yes --offline . tui --once help --no-color --ascii

# 4. Optional: test global command symlink via npm link
npm link
xflash --version
xflash tui
npm unlink -g @pixelapprentice/xflash
```

### Build Standalone Binaries & USB Bundle Locally
```bash
# Build PyInstaller executable + xflash.pyz + SHA256SUMS.txt
.venv/bin/python tools/build_standalone.py --all --verify --checksums

# Build portable USB zip bundle
python3 tools/prepare_offline_usb.py --bundle-zip --bin-dir dist --out dist/xflash-usb-portable.zip
```

---

## 4. Release Procedures (CI/CD)

All release pipelines are automated via GitHub Actions in `.github/workflows/`:

### A. Continuous Verification (`.github/workflows/tests.yml`)
Runs on every push and pull request across `ubuntu-latest`, `windows-latest` and `macos-latest` (Python 3.10–3.13 + Node 20):
- Full Python unit, TUI, and process contract suite (`python -m unittest discover -s tests -v`)
- CLI & TUI smoke checks (`xflash --version`, `xflash tui --once help`, `xflash tui examples/sample_session.json --once rules --width 80 --height 24`, `xflash tui examples/sample_session.json --plain`)
- Linux terminal compatibility checks (`TERM=linux LC_ALL=C` and `TERM=xterm-256color`)
- Clean wheel build verification (`tools/package_release.py`)
- Cross-platform npm bridge test suite (`distribution/npm/test/runner.test.js` + `npm pack --dry-run`)

### B. GitHub Releases: Standalone Binaries, Wheels & USB Bundle (`.github/workflows/release-binaries.yml`)
Triggered on pushing a version tag (`v*`, e.g., `v3.1.0`) or via `workflow_dispatch`:
1. Builds and smoke-tests `xflash-linux-x86_64` on `ubuntu-latest` and `xflash-windows-x86_64.exe` on `windows-latest` using PyInstaller (`--onefile --console`).
2. Builds clean `.whl`, `.tar.gz`, `xflash.pyz`, and `xflash-usb-portable.zip`.
3. Generates `SHA256SUMS.txt` covering every release artifact.
4. Creates/updates the GitHub Release with all assets attached.

### C. Publishing `@pixelapprentice/xflash` to npm (`.github/workflows/publish-npm.yml`)
Triggered on `v*` tag pushes or manually via `workflow_dispatch` (which defaults to `dry_run: true`):
1. Requires repository secret **`NPM_TOKEN`** (Automation token with publish access to `@pixelapprentice/xflash`).
2. Runs `python tools/sync_npm_package.py` and verifies the Git tag matches `package.json` version.
3. Runs `npm test`, packs the tarball, verifies size `< 600 KB`, and tests `npx --yes --offline . --version`.
4. Publishes to npmjs.org with `npm publish --provenance --access public`.

### D. Publishing to PyPI (Optional / Manual)
```bash
python3 tools/package_release.py
python3 -m twine upload dist/xflash-*.whl dist/xflash-*.tar.gz
```
Once published, Python users can run `pipx run xflash tui` or `uvx xflash tui` with zero permanent install.

### Tagging Checklist for Maintainers
1. Update `version` in `pyproject.toml` and `src/xflash/__init__.py`.
2. Run `python3 tools/sync_npm_package.py` so `distribution/npm/package.json` matches.
3. Run `python3 -m unittest discover -s tests -v` and `cd distribution/npm && npm test`.
4. Commit, tag `git tag vX.Y.Z`, and push `git push origin master --tags`.

---

## 5. Offline Integrity & Security Guarantees

- **Zero Telemetry / Zero Phone-Homes:** Neither `bin/xflash.js` nor `xflash` opens outbound sockets or contacts remote registries/APIs at runtime.
- **Zero Third-Party Dependencies:** Both the Python core (`dependencies = []`) and npm bridge (no `dependencies` field) use standard libraries only.
- **Deterministic Checksums:** Release artifacts are accompanied by `SHA256SUMS.txt` for offline integrity verification (`sha256sum -c SHA256SUMS.txt`).
- **npm Provenance:** CI publishes `@pixelapprentice/xflash` with `--provenance` (`id-token: write`) so buyers can verify build origin on npmjs.org.

---

## 6. Troubleshooting Offline Environments

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `Python 3.10+ was not found` | Host laptop has Node.js but lacks Python 3.10+ | Install Python 3.10+, set `XFLASH_PYTHON=/path/to/python3`, or run the standalone `xflash-linux-x86_64` / `xflash-windows-x86_64.exe` binary. |
| Garbled box-drawing characters in legacy Windows `cmd.exe` | Legacy raster font or non-UTF-8 code page | Run `xflash tui --ascii` or `xflash tui --plain --no-color`. |
| Piped output fails or looks wrong | Output redirected to file/pipe | `xflash tui` automatically falls back to `--plain` when stdout is not a TTY. |
| Running inside an air-gapped shop laptop | No internet to fetch `npx` package | Pre-populate npm cache at home (`npx @pixelapprentice/xflash --version`) or copy `xflash-usb-portable.zip` onto a USB drive. |
