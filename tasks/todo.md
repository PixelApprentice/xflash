# Tasks: Cross-Platform Hosting & Distribution Pipeline (`npx`, PyPI, Standalone Offline Binaries)

## Phase 1: Foundation & Packaging Separation

### Task 1: Create reproducible Python wheel/source distribution packaging script without dev fixtures
**Description:** Build a clean packaging pipeline that produces lightweight, pure distribution packages (wheel and sdist) containing only production runtime code (`xflash` package + static web assets) and stripping out test files, development mocks, and scratch data.

**Acceptance criteria:**
- [x] Packaging script or config excludes `tests/`, `research/`, `aegis_data/`, and development artifacts.
- [x] Resulting wheel contains all required static web dashboard assets (`xflash/web/static/*`) and TUI components.
- [x] Output wheel size is under 1MB. (Verified: `xflash-3.1.0-py3-none-any.whl` = 209.6 KB)

**Verification:**
- [x] Tests pass: `python3 -m unittest discover -s tests -v` (213 tests OK)
- [x] Build succeeds: `python3 tools/package_release.py` (uses `python -m build --wheel --sdist`)
- [x] Manual check: Inspect wheel contents using `unzip -l dist/*.whl` to confirm absence of tests/fixtures.

**Dependencies:** None

**Files likely touched:**
- `pyproject.toml`
- `MANIFEST.in`
- `tools/package_release.py`

**Estimated scope:** Small (1-2 files)

---

### Task 2: Implement CLI and TUI process contract test for stdio passthrough, terminal raw mode, and exit codes
**Description:** Implement unit and integration tests verifying that `xflash` behaves as a well-behaved child process: preserving exit codes, forwarding signals (SIGINT/SIGTERM), supporting non-interactive output piping, and validating stdin/stdout behavior when spawned by external process wrappers.

**Acceptance criteria:**
- [x] Test verifies that non-zero exit codes (e.g. invalid arguments or failure states) are correctly propagated to calling processes.
- [x] Test verifies `--plain` and non-TTY execution paths without throwing broken pipe or terminal mode errors.
- [x] Test validates TUI `--once rules` and `--once help` rendering through subprocess execution.

**Verification:**
- [x] Tests pass: `.venv/bin/python -m unittest tests/test_process_contract.py -v` (8 tests OK)
- [x] Build succeeds: `PYTHONPATH=src python3 run.py tui --once help` returns exit code 0

**Dependencies:** None

**Files likely touched:**
- `tests/test_process_contract.py`
- `src/xflash/cli.py`

**Estimated scope:** Small (1-2 files)

---

## Checkpoint: Foundation & Packaging
- [x] All unit and process contract tests pass (`python3 -m unittest discover -s tests -v`).
- [x] Python wheel builds cleanly without packaging extraneous test data.
- [x] CLI exit codes and stdio streams operate reliably in subprocess environments.

---

## Phase 2: npm Package Bridge & Cross-Platform Node Runner

### Task 3: Develop standard-library Node.js launcher (`bin/xflash.js`) with multi-platform Python discovery
**Description:** Implement the standalone, zero-dependency Node.js executable script (`bin/xflash.js`) that serves as the entry point for `npx @pixelapprentice/xflash` and globally installed `xflash`. It automatically detects Python 3.10+ across Windows (`py -3`, `python3`, `python`, AppData paths) and Linux (`python3`, `python3.10`–`python3.14`, `python`), configures `PYTHONPATH` to the bundled `python/` directory, spawns the process with inherited stdio, and handles terminal mode/signals cleanly.

**Acceptance criteria:**
- [x] `bin/xflash.js` is written in pure vanilla Node.js (uses only `child_process`, `fs`, `path`, `os`).
- [x] Probes and discovers Python 3.10+ across Windows and Linux distributions without crashing (macOS excluded from supported target scope).
- [x] Forwards all command-line arguments (e.g. `xflash tui`, `xflash scan --format json`) seamlessly.
- [x] Preserves `stdio: 'inherit'` so that ANSI colors and interactive TUI keystrokes work natively.
- [x] Emits an actionable, clear error message with download links if Python 3.10+ is absent.

**Verification:**
- [x] Tests pass: `node distribution/npm/bin/xflash.js --help`
- [x] Manual check: `node distribution/npm/bin/xflash.js tui --once help` renders the help screen cleanly.

**Dependencies:** Task 1, Task 2

**Files likely touched:**
- `distribution/npm/bin/xflash.js`

**Estimated scope:** Medium (1-2 files)

---

### Task 4: Configure `package.json` and package metadata for `@pixelapprentice/xflash`
**Description:** Create the complete npm packaging manifest and metadata for `@pixelapprentice/xflash`, specifying binary entry points (`"bin": { "xflash": "./bin/xflash.js" }`), license, repository links, engines (`node >= 16`), and file inclusion rules (`bin/`, `python/`, `README.md`, `LICENSE`).

**Acceptance criteria:**
- [x] Package name is strictly valid for npm registry (`@pixelapprentice/xflash`).
- [x] `"bin"` correctly maps `xflash` to `./bin/xflash.js`.
- [x] `"files"` whitelist strictly bundles `bin/`, `python/`, `README.md`, `LICENSE`, excluding any build leftovers.
- [x] `npm pack --dry-run` confirms clean, compact package structure (192.7 KB, 40 files).

**Verification:**
- [x] Build succeeds: `cd distribution/npm && npm pack --dry-run`
- [x] Manual check: Inspected tarball manifest confirming all 36 Python/static files are included with zero `__pycache__`.

**Dependencies:** Task 3

**Files likely touched:**
- `distribution/npm/package.json`
- `distribution/npm/README.md`
- `distribution/npm/.npmignore`
- `distribution/npm/LICENSE`

**Estimated scope:** Small (2-3 files)

---

### Task 5: Implement automated test suite for npm wrapper runner (Windows & Linux mock tests, npx dry-run)
**Description:** Write an automated test suite that executes `bin/xflash.js` via Node.js to verify argument pass-through, version detection, subcommands (`tui`, `scan`, `serve`, `analyze`), exit code transmission, and missing Python error reporting.

**Acceptance criteria:**
- [x] Tests run `node bin/xflash.js` across multiple subcommands and verify matching exit codes and stdout.
- [x] Test simulates missing Python environment (via PATH override) and asserts that the user receives an informative, actionable message.
- [x] Test validates that global executable symlinks (`npm link` simulation) execute as expected.

**Verification:**
- [x] Tests pass: `cd distribution/npm && npm test` (9/9 passing)
- [x] Manual check: `npx --yes --offline . tui --once help` executed from local npm package directory.

**Dependencies:** Task 3, Task 4

**Files likely touched:**
- `distribution/npm/test/runner.test.js`

**Estimated scope:** Small (1-2 files)

---

## Checkpoint: npm Runner Verification
- [x] Node runner executes Python `xflash` cleanly on Linux (Windows execution covered by `windows-latest` CI matrix; path probing verified by unit checks).
- [x] `npm pack` creates a self-contained tarball under 600KB containing pure-Python core (192.7 KB).
- [x] Full automated test suite passes for the Node bridge (9/9 tests).

---

## Phase 3: Standalone Offline Hosting & CI/CD Release Automation

### Task 6: Implement GitHub Actions automated PyInstaller release workflow for Linux ELF and Windows EXE binaries
**Description:** Configure a multi-platform GitHub Actions release workflow that builds standalone, zero-dependency single-file executables for Linux (`xflash-linux-x86_64`) and Windows (`xflash-windows-x86_64.exe`) using PyInstaller, generates SHA256 checksums, and attaches them to GitHub Releases.

**Acceptance criteria:**
- [x] Workflow matrix builds binaries on `ubuntu-latest` and `windows-latest`.
- [x] Windows binary embeds version metadata and console execution flags (`--console`, `--version-file`).
- [x] Generates `SHA256SUMS.txt` for all release assets.
- [x] Executables run without requiring Python or Node to be installed on target systems (Linux `xflash-linux-x86_64` built & verified locally; Windows EXE builds on `windows-latest` in GitHub Actions).

**Verification:**
- [x] Build succeeds: `.venv/bin/python tools/build_standalone.py --all --name xflash-linux-x86_64 --verify --checksums`
- [x] Manual check: `dist/xflash-linux-x86_64 --version` and `dist/xflash-linux-x86_64 tui examples/sample_session.json --once rules` execute properly.

**Dependencies:** Task 1

**Files likely touched:**
- `.github/workflows/release-binaries.yml`
- `tools/build_standalone.py`
- `xflash.spec`

**Estimated scope:** Medium (2-3 files)

---

### Task 7: Implement automated GitHub Actions publishing workflow for `@pixelapprentice/xflash` to npm registry
**Description:** Create a GitHub Actions workflow that stages the verified Python source tree into `distribution/npm/python/`, verifies the package via `npm pack`, and publishes `@pixelapprentice/xflash` to npmjs.org on release tags with provenance.

**Acceptance criteria:**
- [x] Workflow securely consumes `NPM_TOKEN` secret.
- [x] Automatically synchronizes version from `pyproject.toml` to `package.json`.
- [x] Verifies offline package integrity before publishing (`npm test`, tarball < 600 KB, `npx --offline`).
- [x] Supports automated (`v*` tags) and manual dispatch (`dry_run` option) release triggers.

**Verification:**
- [x] Build succeeds: `python3 tools/sync_npm_package.py` and workflow YAML validation pass in `tests/test_distribution.py`.
- [x] Manual check: `npm pack` produces 192.7 KB tarball with verified checksum and metadata.

**Dependencies:** Task 4, Task 5

**Files likely touched:**
- `.github/workflows/publish-npm.yml`
- `tools/sync_npm_package.py`

**Estimated scope:** Medium (2-3 files)

---

### Task 8: Implement portable offline USB bundle builder script and zip packaging
**Description:** Automate the generation of the standalone "Offline Shop Inspection Kit" USB bundle (`xflash-usb-portable.zip`), containing the ready-to-run Windows launcher (`start-xflash.bat`), Linux launcher (`start-xflash.sh`), `autorun.inf`, standalone executables, and zero-trace portable configuration (`.portable`).

**Acceptance criteria:**
- [x] Packaging script bundles launcher scripts, documentation, and standalone executables into a clean zip archive.
- [x] Extracted archive runs immediately when copied to any USB thumb drive without internet access.
- [x] Includes `docs/offline-shop-inspection-guide.md` and offline README.

**Verification:**
- [x] Build succeeds: `python3 tools/prepare_offline_usb.py --bundle-zip --bin-dir dist --out dist/xflash-usb-portable.zip`
- [x] Manual/Automated check: `tests/test_distribution.py::test_usb_bundle_zip_unpacks_and_runs_offline` extracts zip to temp dir and runs `tui --once help`.

**Dependencies:** Task 6

**Files likely touched:**
- `tools/prepare_offline_usb.py`

**Estimated scope:** Small (1-2 files)

---

## Checkpoint: Release Pipeline
- [x] GitHub Actions workflows defined and validated (`tests.yml`, `release-binaries.yml`, `publish-npm.yml`).
- [x] Standalone Linux binary, wheel/sdist, zipapp, and USB bundle compile deterministically with `SHA256SUMS.txt`.
- [x] Automated npm packaging script syncs versions and packages without errors.

---

## Phase 4: Documentation, Verification, & User Guides

### Task 9: Author comprehensive distribution and hosting guide (`docs/distribution.md`)
**Description:** Document the complete distribution architecture, hosting locations, release procedures, token configuration, local development testing with `npm link` / `npx`, and troubleshooting guide for offline environments.

**Acceptance criteria:**
- [x] Explains how `npx @pixelapprentice/xflash` works under the hood.
- [x] Details step-by-step instructions for publishing releases to npm, PyPI, and GitHub Releases.
- [x] Outlines security and offline integrity guarantees (zero telemetry, zero phone-homes).

**Verification:**
- [x] Manual check: Reviewed `docs/distribution.md` for technical clarity, completeness, and adherence to project rules.

**Dependencies:** Task 7, Task 8

**Files likely touched:**
- `docs/distribution.md`

**Estimated scope:** Small (1 file)

---

### Task 10: Update main `README.md` and user-facing installation instructions with `npx` and global CLI usage
**Description:** Update the primary `README.md` with modern, intuitive quickstart commands showcasing instant execution via `npx @pixelapprentice/xflash`, global installation via `npm i -g @pixelapprentice/xflash`, Python native execution (`pipx run xflash` / `uvx xflash`), and USB portable download links.

**Acceptance criteria:**
- [x] Quickstart section prominently features `npx @pixelapprentice/xflash` and `npx @pixelapprentice/xflash tui`.
- [x] Documents global `xflash` command usage after `npm i -g @pixelapprentice/xflash`.
- [x] Maintains clear guidance on offline-first operation and privacy guarantees.

**Verification:**
- [x] Manual check: Verified markdown links, CLI flags, and commands against current implementation.

**Dependencies:** Task 9

**Files likely touched:**
- `README.md`

**Estimated scope:** Small (1 file)

---

## Checkpoint: Complete
- [x] All 10 tasks completed with passing acceptance criteria and local verification steps.
- [x] `@pixelapprentice/xflash` (`npx` / `npm i -g`) and `xflash tui` packaging ready for tag-based CI release (remote npm publish & Windows EXE build trigger on `v*` tag push).
- [x] Standalone Linux binary, USB bundle, CI workflows, and documentation fully prepared.
