#!/usr/bin/env python3
"""Build standalone zero-install single binaries or zipapp packages for Xflash.

Supports two offline packaging options:
1. PyInstaller single-file executable (xflash / xflash.exe)
2. Python Standard Library ZipApp archive (xflash.pyz)
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipapp
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PYPROJECT_PATH = ROOT_DIR / "pyproject.toml"

HIDDEN_IMPORTS = (
    "xflash.desktop",
    "xflash.tui.real",
    "xflash.tui.pscreens",
    "xflash.collectors.linux",
    "xflash.collectors.macos",
    "xflash.collectors.windows",
)


def _read_version() -> str:
    text = PYPROJECT_PATH.read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else "3.1.0"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_checksums(dist_dir: Path) -> Path:
    """Write SHA256SUMS.txt for all release files inside dist_dir."""
    entries = []
    for path in sorted(dist_dir.iterdir()):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            entries.append(f"{_sha256(path)}  {path.name}")
    sums_path = dist_dir / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(entries) + ("\n" if entries else ""), encoding="utf-8")
    return sums_path


def _write_windows_version_file(build_dir: Path, version: str) -> Path:
    parts = [int(x) for x in re.findall(r"\d+", version)[:3]]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = ", ".join(str(p) for p in parts[:4])
    ver_str = ".".join(str(p) for p in parts[:4])
    out = build_dir / "windows_version_info.txt"
    build_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({ver_tuple}),
    prodvers=({ver_tuple}),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', 'PixelApprentice'),
        StringStruct('FileDescription', 'Xflash Offline Laptop Hardware Diagnostics'),
        StringStruct('FileVersion', '{ver_str}'),
        StringStruct('InternalName', 'xflash'),
        StringStruct('LegalCopyright', 'MIT License'),
        StringStruct('OriginalFilename', 'xflash.exe'),
        StringStruct('ProductName', 'Xflash'),
        StringStruct('ProductVersion', '{version}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""",
        encoding="utf-8",
    )
    return out


def build_zipapp(output_path: Path) -> bool:
    """Package the xflash package into a standalone .pyz using stdlib zipapp."""
    print("=" * 76)
    print(" BUILDING STANDALONE ZIPAPP (xflash.pyz)")
    print("=" * 76)

    build_dir = ROOT_DIR / "build" / "zipapp_staging"
    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)

    src_pkg = ROOT_DIR / "src" / "xflash"
    dest_pkg = build_dir / "xflash"
    shutil.copytree(src_pkg, dest_pkg, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.sqlite3"))

    main_file = build_dir / "__main__.py"
    main_file.write_text(
        "import sys\n"
        "from xflash.cli import main\n"
        "if __name__ == '__main__':\n"
        "    sys.exit(main())\n",
        encoding="utf-8",
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    zipapp.create_archive(
        source=build_dir,
        target=output_path,
        interpreter="/usr/bin/env python3" if os.name != "nt" else None,
        compressed=True,
    )

    if os.name != "nt":
        output_path.chmod(output_path.stat().st_mode | 0o111)

    print(f"OK: created standalone ZipApp archive: {output_path.resolve()} ({output_path.stat().st_size / 1024:.1f} KB)")
    return True


def _verify_binary(bin_path: Path) -> bool:
    for args in (["--version"], ["tui", "--once", "help", "--no-color", "--ascii", "--width", "120", "--height", "36"]):
        res = subprocess.run([str(bin_path), *args], capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            print(f"ERROR: standalone binary failed on {args}: {res.stderr}", file=sys.stderr)
            return False
    print(f"OK: verified standalone binary {bin_path.name} (--version and tui --once help)")
    return True


def build_pyinstaller(dist_dir: Path, name: str = "xflash", verify: bool = False, windowed: bool = False) -> bool:
    """Compile a single-file zero-dependency executable using PyInstaller."""
    print("=" * 76)
    print(" COMPILING STANDALONE BINARY WITH PYINSTALLER")
    print("=" * 76)

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is not installed in the current environment.", file=sys.stderr)
        print("Install with: pip install pyinstaller", file=sys.stderr)
        return False

    dist_dir.mkdir(parents=True, exist_ok=True)
    static_dir = ROOT_DIR / "src" / "xflash" / "web" / "static"
    cli_entry = ROOT_DIR / "run.py"

    separator = ";" if os.name == "nt" else ":"
    add_data = f"{static_dir}{separator}xflash/web/static"

    base_name = name[:-4] if name.lower().endswith(".exe") else name
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed" if windowed else "--console",
        "--name",
        base_name,
        "--paths",
        str(ROOT_DIR / "src"),
        "--add-data",
        add_data,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(ROOT_DIR / "build" / "pyinstaller"),
        "--specpath",
        str(ROOT_DIR / "build" / "pyinstaller"),
    ]
    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])

    if os.name == "nt":
        ver_file = _write_windows_version_file(ROOT_DIR / "build" / "pyinstaller", _read_version())
        cmd.extend(["--version-file", str(ver_file)])

    cmd.append(str(cli_entry))

    print(f"Running command: {' '.join(cmd)}")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print(f"ERROR: PyInstaller failed with exit code {result.returncode}", file=sys.stderr)
        return False

    exe_suffix = ".exe" if os.name == "nt" else ""
    out_bin = dist_dir / f"{base_name}{exe_suffix}"
    print(f"OK: standalone binary built: {out_bin.resolve()} ({out_bin.stat().st_size / (1024 * 1024):.1f} MB)")
    if verify:
        return _verify_binary(out_bin)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Package Xflash as a standalone single executable or archive.")
    parser.add_argument("--all", action="store_true", help="Build both PyInstaller binary and stdlib zipapp archive")
    parser.add_argument("--pyinstaller", action="store_true", help="Compile single-file binary with PyInstaller")
    parser.add_argument("--zipapp", action="store_true", help="Create .pyz zipapp archive using Python stdlib")
    parser.add_argument("--out", type=Path, help="Output destination directory or file")
    parser.add_argument("--name", default="xflash", help="Executable name (default: xflash)")
    parser.add_argument("--windowed", action="store_true", help="Build desktop GUI binary without terminal console window")
    parser.add_argument("--verify", action="store_true", help="Run smoke checks on built binary")
    parser.add_argument("--checksums", action="store_true", help="Generate SHA256SUMS.txt in output directory")
    args = parser.parse_args()

    if args.all:
        dist_dir = args.out or (ROOT_DIR / "dist")
        p_ok = build_pyinstaller(dist_dir, name=args.name, verify=args.verify, windowed=args.windowed)
        z_ok = build_zipapp(dist_dir / "xflash.pyz")
        if args.checksums and dist_dir.is_dir():
            sums = write_checksums(dist_dir)
            print(f"OK: wrote checksums to {sums}")
        return 0 if (p_ok and z_ok) else 1
    elif args.pyinstaller:
        dist_dir = args.out or (ROOT_DIR / "dist")
        success = build_pyinstaller(dist_dir, name=args.name, verify=args.verify, windowed=args.windowed)
        if success and args.checksums:
            sums = write_checksums(dist_dir)
            print(f"OK: wrote checksums to {sums}")
        return 0 if success else 1
    else:
        out_file = args.out or (ROOT_DIR / "dist" / "xflash.pyz")
        success = build_zipapp(out_file)
        if success and args.checksums:
            sums = write_checksums(out_file.parent)
            print(f"OK: wrote checksums to {sums}")
        return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
