#!/usr/bin/env python3
"""Stage the verified pure-Python `xflash` package into `distribution/npm/python/`
and synchronize version metadata from `pyproject.toml` to `distribution/npm/package.json`.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PYPROJECT_PATH = ROOT_DIR / "pyproject.toml"
SRC_PKG = ROOT_DIR / "src" / "xflash"
NPM_DIR = ROOT_DIR / "distribution" / "npm"
NPM_PKG_JSON = NPM_DIR / "package.json"
NPM_PYTHON_DIR = NPM_DIR / "python"
ROOT_LICENSE = ROOT_DIR / "LICENSE"
NPM_LICENSE = NPM_DIR / "LICENSE"

IGNORE_PATTERNS = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    "*.pyo",
    "*.pyd",
    ".DS_Store",
    "*.sqlite3",
)


def read_pyproject_version() -> str:
    text = PYPROJECT_PATH.read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise RuntimeError(f"Could not find version in {PYPROJECT_PATH}")
    return match.group(1)


def sync_npm_package(verify: bool = True) -> dict:
    version = read_pyproject_version()
    if not SRC_PKG.is_dir():
        raise RuntimeError(f"Source package not found: {SRC_PKG}")

    dest_pkg = NPM_PYTHON_DIR / "xflash"
    if NPM_PYTHON_DIR.exists():
        shutil.rmtree(NPM_PYTHON_DIR)
    NPM_PYTHON_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SRC_PKG, dest_pkg, ignore=IGNORE_PATTERNS)

    if ROOT_LICENSE.is_file():
        shutil.copy2(ROOT_LICENSE, NPM_LICENSE)

    if NPM_PKG_JSON.is_file():
        pkg_data = json.loads(NPM_PKG_JSON.read_text(encoding="utf-8"))
        if pkg_data.get("version") != version:
            pkg_data["version"] = version
            NPM_PKG_JSON.write_text(json.dumps(pkg_data, indent=2) + "\n", encoding="utf-8")

    staged_files = [p for p in dest_pkg.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in staged_files)

    if verify:
        required = (
            dest_pkg / "__init__.py",
            dest_pkg / "cli.py",
            dest_pkg / "collectors" / "macos.py",
            dest_pkg / "collectors" / "inventory.py",
            dest_pkg / "tui" / "app.py",
            dest_pkg / "tui" / "cli.py",
            dest_pkg / "web" / "static" / "index.html",
            dest_pkg / "web" / "static" / "lite.html",
        )
        missing = [str(p.relative_to(NPM_DIR)) for p in required if not p.is_file()]
        if missing:
            raise RuntimeError(f"Staged npm python payload missing files: {missing}")

        assets_dir = dest_pkg / "web" / "static" / "assets"
        if not any(assets_dir.glob("*.js")) or not any(assets_dir.glob("*.css")):
            raise RuntimeError("Staged npm python payload missing built frontend JS/CSS assets")

        forbidden = [
            str(p.relative_to(NPM_DIR))
            for p in dest_pkg.rglob("*")
            if "__pycache__" in p.parts or p.suffix in (".pyc", ".sqlite3")
        ]
        if forbidden:
            raise RuntimeError(f"Staged npm python payload contains forbidden files: {forbidden}")

    return {"version": version, "files": len(staged_files), "bytes": total_bytes}


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Xflash Python payload and version into distribution/npm/.")
    parser.add_argument("--no-verify", action="store_true", help="Skip post-copy verification")
    args = parser.parse_args()

    info = sync_npm_package(verify=not args.no_verify)
    print(
        f"OK: synced xflash v{info['version']} into distribution/npm/python/ "
        f"({info['files']} files, {info['bytes'] / 1024:.1f} KB uncompressed)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
