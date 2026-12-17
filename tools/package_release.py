#!/usr/bin/env python3
"""Build and verify reproducible Python wheel and sdist packages for Xflash.

Produces clean distributions containing only production runtime code (`xflash`
package + bundled `xflash/web/static/*` assets) and verifies that dev fixtures,
tests, research notes, and local databases are excluded.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
MAX_WHEEL_BYTES = 1_048_576  # 1 MB ceiling from tasks/todo.md

REQUIRED_IN_WHEEL = (
    "xflash/__init__.py",
    "xflash/cli.py",
    "xflash/analysis.py",
    "xflash/tui/app.py",
    "xflash/tui/cli.py",
    "xflash/tui/pscreens.py",
    "xflash/collectors/inventory.py",
    "xflash/collectors/macos.py",
    "xflash/collectors/linux.py",
    "xflash/collectors/windows.py",
    "xflash/web/static/index.html",
    "xflash/web/static/lite.html",
    "xflash/web/static/lite.js",
    "xflash/web/static/favicon.svg",
)

FORBIDDEN_PREFIXES = (
    "tests/",
    "research/",
    "aegis_data/",
    "aegis_reports/",
    "xflash_data/",
    "xflash_reports/",
    "distribution/",
    ".taste-skill/",
)


def stage_sources(root: Path, stage: Path) -> None:
    """Build only current sources, independent of stale setuptools caches."""
    stage.mkdir(parents=True, exist_ok=True)
    for name in ("pyproject.toml", "MANIFEST.in", "LICENSE", "README.md"):
        shutil.copy2(root / name, stage / name)
    shutil.copytree(root / "src/xflash", stage / "src/xflash",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.sqlite3*"))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_wheel(wheel_path: Path) -> list[str]:
    errors: list[str] = []
    size = wheel_path.stat().st_size
    if size >= MAX_WHEEL_BYTES:
        errors.append(f"wheel {wheel_path.name} exceeds 1 MB limit ({size:,} bytes)")

    with zipfile.ZipFile(wheel_path, "r") as zf:
        names = zf.namelist()

    for req in REQUIRED_IN_WHEEL:
        if req not in names:
            errors.append(f"wheel missing required runtime file: {req}")

    if not any(n.startswith("xflash/web/static/assets/") and n.endswith(".js") for n in names):
        errors.append("wheel missing built frontend JS bundle in xflash/web/static/assets/")
    if not any(n.startswith("xflash/web/static/assets/") and n.endswith(".css") for n in names):
        errors.append("wheel missing built frontend CSS bundle in xflash/web/static/assets/")

    for name in names:
        if name.startswith(FORBIDDEN_PREFIXES) or "__pycache__" in name or name.endswith((".pyc", ".sqlite3")):
            errors.append(f"wheel contains forbidden artifact: {name}")

    return errors


def verify_sdist(sdist_path: Path) -> list[str]:
    errors: list[str] = []
    with tarfile.open(sdist_path, "r:gz") as tf:
        names = tf.getnames()

    for name in names:
        # Strip top-level <pkg>-<ver>/ directory
        rel = name.split("/", 1)[1] if "/" in name else name
        if rel.startswith(FORBIDDEN_PREFIXES) or "__pycache__" in rel or rel.endswith((".pyc", ".sqlite3")):
            errors.append(f"sdist contains forbidden artifact: {rel}")
    return errors


def package_release(out_dir: Path, clean: bool = True, verify_only: bool = False) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)

    if not verify_only:
        if clean:
            for pattern in ("*.whl", "*.tar.gz"):
                for existing in out_dir.glob(pattern):
                    existing.unlink()

        with tempfile.TemporaryDirectory(prefix="xflash-package-") as td:
            stage = Path(td)
            stage_sources(ROOT_DIR, stage)
            # The checkout's build/ directory can be mistaken for the build module.
            probe = subprocess.run([sys.executable, "-c", "from build import ProjectBuilder"],
                                   cwd=stage, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if probe.returncode == 0:
                cmd = [sys.executable, "-m", "build", "--wheel", "--sdist", "--no-isolation",
                       "--outdir", str(out_dir.resolve()), "."]
            else:
                print("Notice: build unavailable, building the wheel only.", file=sys.stderr)
                cmd = [sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
                       "--wheel-dir", str(out_dir.resolve()), "."]
            res = subprocess.run(cmd, cwd=stage)
            if res.returncode != 0:
                return res.returncode

    wheels = sorted(out_dir.glob("xflash-*.whl"))
    sdists = sorted(out_dir.glob("xflash-*.tar.gz"))

    if not wheels:
        print(f"ERROR: no wheel found in {out_dir}", file=sys.stderr)
        return 1

    all_errors: list[str] = []
    for whl in wheels:
        errs = verify_wheel(whl)
        all_errors.extend(errs)
        print(f"WHEEL  {whl.name}  ({whl.stat().st_size / 1024:.1f} KB)  sha256={_sha256(whl)}")

    for sdist in sdists:
        errs = verify_sdist(sdist)
        all_errors.extend(errs)
        print(f"SDIST  {sdist.name}  ({sdist.stat().st_size / 1024:.1f} KB)  sha256={_sha256(sdist)}")

    if all_errors:
        print("\nVERIFICATION FAILED:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("OK: distribution archives verified clean.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and verify clean Xflash wheel and sdist packages.")
    parser.add_argument("--out", type=Path, default=ROOT_DIR / "dist", help="Output directory (default: dist/)")
    parser.add_argument("--no-clean", action="store_true", help="Keep existing wheel/sdist files in output directory")
    parser.add_argument("--verify-only", action="store_true", help="Verify existing artifacts without rebuilding")
    args = parser.parse_args()
    return package_release(args.out, clean=not args.no_clean, verify_only=args.verify_only)


if __name__ == "__main__":
    raise SystemExit(main())
