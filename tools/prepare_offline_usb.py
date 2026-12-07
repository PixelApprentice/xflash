#!/usr/bin/env python3
"""Tool to prepare a 100% self-contained USB drive or zip bundle for shop inspections.

Supports two workflows:
1. Direct USB preparation (`prepare-usb.sh` / `prepare-usb.bat`): downloads and
   extracts Windows Embeddable Python (~10 MB) into `./python/` on a USB drive.
2. Offline shop kit zip builder (`--bundle-zip`): creates `dist/xflash-usb-portable.zip`
   containing source code, launchers, `.portable` marker, offline documentation,
   and optional standalone executables.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PYTHON_EMBED_VERSION = "3.11.9"
PYTHON_EMBED_URL = f"https://www.python.org/ftp/python/{PYTHON_EMBED_VERSION}/python-{PYTHON_EMBED_VERSION}-embed-amd64.zip"

USB_ROOT_FILES = (
    "LICENSE",
    "README.md",
    ".portable",
    "auto-scan.bat",
    "auto-scan.sh",
    "autorun.inf",
    "autorun.sh",
    "run.py",
    "run-portable.sh",
    "start-xflash.bat",
    "start-xflash.sh",
    "xflash",
    "xflash.desktop",
)


def prepare_usb(target_dir: Path, zip_file: Path | None = None) -> bool:
    print("=" * 76)
    print(" XFLASH USB OFFLINE RUNTIME PREPARATOR")
    print(" Check before you pay · Zero-install standalone USB package")
    print("=" * 76)

    python_dir = target_dir / "python"
    python_dir.mkdir(parents=True, exist_ok=True)

    zip_path = zip_file
    if not zip_path or not zip_path.is_file():
        zip_path = target_dir / f"python-{PYTHON_EMBED_VERSION}-embed-amd64.zip"
        if not zip_path.is_file():
            print(f"\n[1/4] Downloading official Windows Embeddable Python ({PYTHON_EMBED_VERSION}) (~10 MB)...")
            print(f"      Source: {PYTHON_EMBED_URL}")
            try:
                urllib.request.urlretrieve(PYTHON_EMBED_URL, zip_path)
                print("      OK: download complete.")
            except Exception as exc:
                print(f"      ERROR: download failed: {exc}", file=sys.stderr)
                print("\nManual Alternative:")
                print(f"1. Download '{PYTHON_EMBED_URL}' manually.")
                print(f"2. Extract its contents into: {python_dir}")
                return False
        else:
            print(f"\n[1/4] Found existing embeddable archive: {zip_path.name}")
    else:
        print(f"\n[1/4] Using specified archive: {zip_path}")

    print(f"\n[2/4] Extracting runtime into {python_dir.resolve()}...")
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(python_dir)
        print("      OK: extracted all runtime files.")
    except Exception as exc:
        print(f"      ERROR: extraction failed: {exc}", file=sys.stderr)
        return False

    print("\n[3/4] Configuring Python search path (_pth file)...")
    pth_files = list(python_dir.glob("*._pth"))
    if not pth_files:
        pth_path = python_dir / f"python{PYTHON_EMBED_VERSION.replace('.', '')[:3]}._pth"
    else:
        pth_path = pth_files[0]

    pth_content = f"""python{PYTHON_EMBED_VERSION.replace('.', '')[:3]}.zip
.
..\\src
..\\
import site
"""
    pth_path.write_text(pth_content, encoding="utf-8")
    print(f"      OK: updated {pth_path.name} to auto-import Xflash from USB root.")

    if zip_path.name.startswith("python-") and zip_path.parent == target_dir:
        try:
            zip_path.unlink()
        except OSError:
            pass

    print("\n[4/4] Verifying USB structure...")
    exe_path = python_dir / "python.exe"
    if exe_path.is_file():
        print("      OK: python.exe verified in ./python/ folder.")
    else:
        print("      Notice: python.exe not found in extracted folder.")
    return True


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def bundle_usb_zip(out_zip: Path, bin_dir: Path | None = None) -> Path:
    """Create a clean, portable xflash-usb-portable.zip ready to unpack onto any USB drive."""
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    if out_zip.exists():
        out_zip.unlink()

    staging = ROOT_DIR / "build" / "usb_bundle_staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    # 1. Copy runtime source tree cleanly
    shutil.copytree(
        ROOT_DIR / "src" / "xflash",
        staging / "src" / "xflash",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.sqlite3", ".DS_Store"),
    )

    # 2. Copy root launchers, .portable marker, and license/README
    for name in USB_ROOT_FILES:
        src = ROOT_DIR / name
        if src.is_file():
            shutil.copy2(src, staging / name)

    if not (staging / ".portable").exists():
        (staging / ".portable").write_text("XFLASH_PORTABLE=1\n", encoding="utf-8")

    # 3. Copy offline documentation
    guide = ROOT_DIR / "docs" / "offline-shop-inspection-guide.md"
    if guide.is_file():
        (staging / "docs").mkdir(parents=True, exist_ok=True)
        shutil.copy2(guide, staging / "docs" / guide.name)

    # 4. Create zero-trace storage directories
    (staging / "xflash_data").mkdir(exist_ok=True)
    (staging / "xflash_reports").mkdir(exist_ok=True)

    # 5. Include standalone executables/zipapp from bin_dir if present
    search_dir = bin_dir or (ROOT_DIR / "dist")
    if search_dir.is_dir():
        for name in ("xflash.pyz", "xflash.exe", "xflash-windows-x86_64.exe", "xflash-linux-x86_64"):
            cand = search_dir / name
            if cand.is_file():
                dest_name = "xflash.exe" if name == "xflash-windows-x86_64.exe" else name
                shutil.copy2(cand, staging / dest_name)

    # 6. Zip into deterministic archive
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(staging.rglob("*")):
            arcname = item.relative_to(staging).as_posix()
            if item.is_dir():
                if not any(item.iterdir()):
                    zf.writestr(arcname + "/", b"")
            else:
                zf.write(item, arcname)

    print(
        f"OK: created portable USB bundle {out_zip.resolve()} "
        f"({out_zip.stat().st_size / 1024:.1f} KB, sha256={_sha256(out_zip)})"
    )
    return out_zip


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare offline USB with embeddable Python or build portable USB zip.")
    parser.add_argument("--target", type=Path, default=Path.cwd(), help="Target directory (default: current directory)")
    parser.add_argument("--zip", type=Path, help="Path to already downloaded python-*-embed-amd64.zip")
    parser.add_argument("--bundle-zip", action="store_true", help="Build standalone xflash-usb-portable.zip bundle")
    parser.add_argument("--out", type=Path, default=ROOT_DIR / "dist" / "xflash-usb-portable.zip",
                        help="Output zip path when using --bundle-zip")
    parser.add_argument("--bin-dir", type=Path, help="Optional directory containing standalone binaries to bundle")
    args = parser.parse_args()

    if args.bundle_zip:
        bundle_usb_zip(args.out, bin_dir=args.bin_dir)
        return 0

    success = prepare_usb(target_dir=args.target, zip_file=args.zip)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
