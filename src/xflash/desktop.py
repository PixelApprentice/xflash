"""Cross-platform native desktop window launcher and OS shortcut installer for Xflash.

Runs 100% offline with zero third-party dependencies using installed Chromium/Edge/Chrome
in chromeless `--app=` window mode (falling back cleanly to default browser), cleanly shutting
down the loopback server when the desktop window exits.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path, PureWindowsPath
from typing import Callable

from .analysis import analyze_snapshot
from .db import Database, get_default_db_path, get_reports_dir, is_portable_mode
from .presentation import sanitize_session_id
from .report import to_html, to_json
from .web.server import STATIC_DIR, create_server

WIN_BROWSER_CANDIDATES = (
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
    r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe",
)

WIN_PATH_NAMES = ("msedge.exe", "chrome.exe", "brave.exe", "chromium.exe")

LINUX_BROWSER_NAMES = (
    "chromium",
    "chromium-browser",
    "google-chrome",
    "google-chrome-stable",
    "microsoft-edge",
    "microsoft-edge-stable",
    "brave-browser",
    "vivaldi",
    "ungoogled-chromium",
)

LINUX_FLATPAK_PATHS = (
    "/var/lib/flatpak/exports/bin/org.chromium.Chromium",
    "/var/lib/flatpak/exports/bin/com.google.Chrome",
    "/var/lib/flatpak/exports/bin/com.microsoft.Edge",
    "/var/lib/flatpak/exports/bin/com.brave.Browser",
)


def _expand_win_path(raw: str, env: dict[str, str]) -> str:
    expanded = raw
    for key, val in env.items():
        expanded = expanded.replace(f"%{key}%", val)
    return expanded


def find_app_browser(
    platform_name: str | None = None,
    *,
    env: dict[str, str] | None = None,
    which_fn: Callable[[str], str | None] | None = None,
    isfile_fn: Callable[[str], bool] | None = None,
) -> tuple[str, str] | None:
    """Locate an installed Chromium-family binary supporting native `--app=` windows."""
    plat = platform_name or sys.platform
    env_map = dict(os.environ) if env is None else env
    which = which_fn or shutil.which
    isfile = isfile_fn or os.path.isfile

    if plat == "win32":
        for name in WIN_PATH_NAMES:
            resolved = which(name)
            if resolved:
                return resolved, name.replace(".exe", "")
        for tpl in WIN_BROWSER_CANDIDATES:
            cand = _expand_win_path(tpl, env_map)
            if "%" not in cand and isfile(cand):
                return cand, PureWindowsPath(cand).stem.lower()
        return None

    if plat == "darwin":
        for base in (Path("/Applications"), Path.home() / "Applications"):
            for name in ("Google Chrome", "Microsoft Edge", "Chromium", "Brave Browser"):
                binary = base / f"{name}.app" / "Contents/MacOS" / name
                if isfile(str(binary)):
                    return str(binary), name
        return None

    for name in LINUX_BROWSER_NAMES:
        resolved = which(name)
        if resolved:
            return resolved, name
    for fp in LINUX_FLATPAK_PATHS:
        if isfile(fp):
            return fp, Path(fp).name.lower()
    return None


def build_app_launch_args(
    browser_path: str,
    url: str,
    user_data_dir: Path,
    *,
    width: int = 1280,
    height: int = 860,
) -> list[str]:
    """Build safe Chromium/Edge app-mode flags for a dedicated desktop window."""
    return [
        browser_path,
        f"--app={url}",
        "--class=XflashDesktop",
        "--new-window",
        f"--window-size={width},{height}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        f"--user-data-dir={user_data_dir}",
    ]


def _desktop_launcher_command(portable: bool = False) -> tuple[str, list[str]]:
    """Resolve executable & argument prefix for OS desktop shortcuts."""
    if getattr(sys, "frozen", False):
        args = ["desktop"]
        if portable:
            args.append("--portable")
        return sys.executable, args

    cli_exe = shutil.which("xflash")
    if cli_exe:
        args = ["desktop"]
        if portable:
            args.append("--portable")
        return cli_exe, args

    repo_run = Path(__file__).resolve().parent.parent.parent / "run.py"
    target = str(repo_run) if repo_run.is_file() else "-m xflash.cli"
    py_exe = sys.executable
    if target == "-m xflash.cli":
        args = ["-m", "xflash.cli", "desktop"]
    else:
        args = [target, "desktop"]
    if portable:
        args.append("--portable")
    return py_exe, args


def _format_exec_line(exe: str, args: list[str]) -> str:
    quoted = [f'"{exe}"' if " " in exe else exe]
    for a in args:
        quoted.append(f'"{a}"' if " " in a else a)
    return " ".join(quoted)


def install_desktop_shortcut(
    *,
    platform_name: str | None = None,
    home_dir: Path | None = None,
    portable: bool = False,
    executor: Callable[[list[str]], int] | None = None,
) -> Path:
    """Install OS application menu / Desktop shortcut pointing to `xflash desktop`."""
    plat = platform_name or sys.platform
    home = home_dir or Path.home()
    exe, base_args = _desktop_launcher_command(portable=portable)

    if plat == "win32":
        desktop_dir = home / "Desktop"
        desktop_dir.mkdir(parents=True, exist_ok=True)
        lnk_path = desktop_dir / "Xflash Diagnostics.lnk"
        arg_str = subprocess.list2cmdline(base_args)
        ps_target = exe.replace("'", "''")
        ps_lnk = str(lnk_path).replace("'", "''")
        ps_args = arg_str.replace("'", "''")
        ps_script = (
            "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');"
            "$s.TargetPath='{tgt}';$s.Arguments='{args}';"
            "$s.Description='Xflash Offline Laptop Diagnostics';$s.Save()"
        ).format(lnk=ps_lnk, tgt=ps_target, args=ps_args)
        sys_ps = os.path.join(
            os.environ.get("SystemRoot", r"C:\Windows"),
            "System32",
            "WindowsPowerShell",
            "v1.0",
            "powershell.exe",
        )
        ps_bin = sys_ps if os.path.isfile(sys_ps) else (shutil.which("powershell.exe") or "powershell.exe")
        cmd = [ps_bin, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script]
        if executor is not None:
            rc = executor(cmd)
        else:
            rc = subprocess.run(cmd, check=False, capture_output=True).returncode
        if rc != 0:
            raise OSError(f"Failed to create Windows shortcut (exit {rc})")
        return lnk_path

    if plat == "darwin":
        launcher = home / "Desktop" / "Xflash Diagnostics.command"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text("#!/bin/sh\nexec " + shlex.join([exe, *base_args]) + "\n", encoding="utf-8")
        launcher.chmod(0o700)
        return launcher

    # Linux FreeDesktop XDG menu entry & SVG icon
    icon_dir = home / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps"
    icon_dir.mkdir(parents=True, exist_ok=True)
    icon_dest = icon_dir / "xflash.svg"
    icon_src = STATIC_DIR / "favicon.svg"
    if icon_src.is_file():
        shutil.copy2(icon_src, icon_dest)

    apps_dir = home / ".local" / "share" / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    desktop_file = apps_dir / "xflash.desktop"
    exec_main = _format_exec_line(exe, base_args)
    auto_args = [a for a in base_args] + ["--auto"]
    exec_auto = _format_exec_line(exe, auto_args)
    tui_args = [("tui" if a == "desktop" else a) for a in base_args] + ["--auto"]
    exec_tui = _format_exec_line(exe, tui_args)

    content = f"""[Desktop Entry]
Version=1.0
Type=Application
Name=Xflash Laptop Diagnostics
GenericName=Offline Hardware Diagnostics
Comment=Check before you pay - Offline used-laptop diagnostic desktop app
Exec={exec_main}
Icon={icon_dest if icon_dest.is_file() else 'utilities-system-monitor'}
Terminal=false
StartupWMClass=XflashDesktop
Categories=System;HardwareSettings;Utility;
Keywords=hardware;diagnostic;laptop;battery;smart;nvme;xflash;
StartupNotify=true
Actions=AutoScan;TerminalUI;

[Desktop Action AutoScan]
Name=Auto-Scan This Laptop
Exec={exec_auto}

[Desktop Action TerminalUI]
Name=Launch Terminal UI (TUI)
Exec={exec_tui}
"""
    desktop_file.write_text(content, encoding="utf-8")
    return desktop_file


def _prepare_auto_session(claims: dict | None, portable: bool) -> str | None:
    from .cli import _collect_live_or_fallback

    snapshot = _collect_live_or_fallback(claims or {})
    report = analyze_snapshot(snapshot)
    db_path = get_default_db_path(portable=portable)
    session_id = str((snapshot.get("inspection") or {}).get("id") or "AUTO-DESKTOP")
    try:
        saved = Database(db_path).save_session(snapshot, report, operator_notes="Desktop Auto-Scan")
        if saved:
            session_id = str(saved)
    except Exception:
        pass
    try:
        r_dir = get_reports_dir(portable=portable)
        r_dir.mkdir(parents=True, exist_ok=True)
        safe_id = sanitize_session_id(session_id, fallback="AUTO-DESKTOP")
        (r_dir / f"auto-{safe_id}.html").write_text(to_html(report), encoding="utf-8")
        (r_dir / f"auto-{safe_id}.json").write_text(to_json(report), encoding="utf-8")
    except OSError:
        pass
    return session_id


def run_desktop_app(
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    portable: bool | None = None,
    auto_scan: bool = False,
    claims: dict | None = None,
    lens: str = "buyer",
    browser_mode: bool = True,
) -> int:
    """Start local Xflash server and open a standalone desktop window cleanly."""
    is_portable = is_portable_mode() if portable is None else portable

    initial_params: list[str] = []
    if auto_scan:
        sid = _prepare_auto_session(claims, portable=is_portable)
        if sid:
            initial_params.append(f"session={sid}")
    if lens in ("buyer", "expert"):
        initial_params.append(f"lens={lens}")

    try:
        server = create_server(host=host, port=port, portable=is_portable, desktop_mode=True)
    except OSError:
        if port == 0:
            raise
        server = create_server(host=host, port=0, portable=is_portable, desktop_mode=True)

    actual_port = server.server_address[1]
    query = ("/?" + "&".join(initial_params)) if initial_params else "/"
    url = f"http://{host}:{actual_port}{query}"

    srv_thread = threading.Thread(target=server.serve_forever, daemon=True, name="xflash-desktop-srv")
    srv_thread.start()

    try:
        if sys.stdout is not None:
            mode_label = "USB DESKTOP PORTABLE" if is_portable else "DESKTOP"
            print(f"Xflash [{mode_label}] listening locally at: {url}")

        browser = find_app_browser() if browser_mode else None
        has_display = (sys.platform in ("win32", "darwin")) or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))

        if browser_mode and browser and has_display:
            browser_path, kind = browser
            if sys.stdout is not None:
                print(f"Opening native app window via {kind} (--app mode)...")
            with tempfile.TemporaryDirectory(prefix="xflash-desktop-") as profile_dir:
                cmd = build_app_launch_args(browser_path, url, Path(profile_dir))
                t0 = time.monotonic()
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                rc = proc.wait()
                elapsed = time.monotonic() - t0
                # If an existing browser process swallowed the window immediately, keep server alive briefly / until Ctrl+C.
                if rc == 0 and elapsed < 2.0:
                    while srv_thread.is_alive():
                        time.sleep(0.5)
        else:
            if browser_mode and has_display:
                threading.Thread(target=lambda: (time.sleep(0.35), webbrowser.open(url)), daemon=True).start()
            while srv_thread.is_alive():
                time.sleep(0.5)
    except KeyboardInterrupt:
        if sys.stdout is not None:
            print("\nClosing Xflash Desktop cleanly...")
    finally:
        server.shutdown()
        server.server_close()
    return 0
