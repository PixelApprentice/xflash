"""Tests for cross-platform native Desktop app launcher and OS shortcut installer."""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

from xflash.cli import build_parser
from xflash.desktop import (
    build_app_launch_args,
    find_app_browser,
    install_desktop_shortcut,
    run_desktop_app,
)
from xflash.web.server import create_server


class DesktopBrowserDetectionTests(unittest.TestCase):
    def test_windows_finds_edge_from_program_files(self):
        env = {"ProgramFiles(x86)": r"C:\Program Files (x86)", "ProgramFiles": r"C:\Program Files", "LocalAppData": r"C:\Users\Buyer\AppData\Local"}
        target = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        found = find_app_browser(
            "win32",
            env=env,
            which_fn=lambda _: None,
            isfile_fn=lambda p: p == target,
        )
        self.assertEqual(found, (target, "msedge"))

    def test_windows_finds_chrome_when_edge_missing(self):
        found = find_app_browser(
            "win32",
            env={},
            which_fn=lambda name: r"C:\Chrome\chrome.exe" if name == "chrome.exe" else None,
            isfile_fn=lambda _: False,
        )
        self.assertEqual(found, (r"C:\Chrome\chrome.exe", "chrome"))

    def test_linux_finds_chromium_or_flatpak(self):
        found_path = find_app_browser(
            "linux",
            which_fn=lambda name: "/usr/bin/chromium" if name == "chromium" else None,
            isfile_fn=lambda _: False,
        )
        self.assertEqual(found_path, ("/usr/bin/chromium", "chromium"))

        found_fp = find_app_browser(
            "linux",
            which_fn=lambda _: None,
            isfile_fn=lambda p: p.endswith("com.google.Chrome"),
        )
        self.assertIsNotNone(found_fp)
        self.assertIn("Chrome", found_fp[0])

    def test_returns_none_when_no_app_browser_installed(self):
        self.assertIsNone(find_app_browser("linux", which_fn=lambda _: None, isfile_fn=lambda _: False))
        self.assertIsNone(find_app_browser("win32", env={}, which_fn=lambda _: None, isfile_fn=lambda _: False))

    def test_build_app_launch_args_uses_isolated_profile(self):
        args = build_app_launch_args("/usr/bin/chromium", "http://127.0.0.1:8080/?lens=buyer", Path("/tmp/xflash-prof"))
        self.assertIn("--app=http://127.0.0.1:8080/?lens=buyer", args)
        self.assertIn("--class=XflashDesktop", args)
        self.assertIn("--no-first-run", args)
        self.assertIn("--disable-extensions", args)
        self.assertIn("--user-data-dir=/tmp/xflash-prof", args)


class DesktopShortcutAndServerTests(unittest.TestCase):
    def test_install_linux_desktop_entry_and_icon(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            desktop_path = install_desktop_shortcut(platform_name="linux", home_dir=home, portable=False)
            self.assertTrue(desktop_path.is_file())
            text = desktop_path.read_text(encoding="utf-8")
            self.assertIn("Terminal=false", text)
            self.assertIn("StartupWMClass=XflashDesktop", text)
            self.assertIn("Actions=AutoScan;TerminalUI;", text)
            self.assertTrue((home / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "xflash.svg").is_file())

    def test_install_windows_shortcut_invokes_powershell(self):
        captured: list[list[str]] = []

        def fake_exec(cmd: list[str]) -> int:
            captured.append(cmd)
            return 0

        with tempfile.TemporaryDirectory() as td:
            lnk = install_desktop_shortcut(platform_name="win32", home_dir=Path(td), portable=True, executor=fake_exec)
            self.assertEqual(lnk.name, "Xflash Diagnostics.lnk")
            self.assertEqual(len(captured), 1)
            cmd_str = " ".join(captured[0])
            self.assertIn("WScript.Shell", cmd_str)
            self.assertIn("--portable", cmd_str)

    def test_health_reports_desktop_mode_flag(self):
        with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False) as tf:
            db_path = tf.name
        from xflash.db import Database

        srv = create_server(host="127.0.0.1", port=0, db=Database(db_path), desktop_mode=True)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data["desktop_mode"])
            self.assertTrue(data["offline_mode"])
        finally:
            srv.shutdown()
            srv.server_close()
            Path(db_path).unlink(missing_ok=True)

    def test_cli_desktop_subcommand_parses_flags(self):
        args = build_parser().parse_args(["desktop", "--portable", "--auto", "--lens", "expert", "--install"])
        self.assertEqual(args.subcommand, "desktop")
        self.assertTrue(args.portable)
        self.assertTrue(args.auto)
        self.assertEqual(args.lens, "expert")
        self.assertTrue(args.install)

    def test_run_desktop_app_auto_scan_and_clean_exit(self):
        fake_proc = MagicMock()
        fake_proc.wait.return_value = 0

        with tempfile.TemporaryDirectory() as td, \
             patch("xflash.desktop.find_app_browser", return_value=("/usr/bin/chromium", "chromium")), \
             patch("xflash.desktop._prepare_auto_session", return_value="DESK-AUTO-1"), \
             patch("xflash.desktop.subprocess.Popen", return_value=fake_proc) as popen_mock, \
             patch("xflash.desktop.time.monotonic", side_effect=[0.0, 5.0]), \
             patch.dict("os.environ", {"DISPLAY": ":0", "XFLASH_PORTABLE_DIR": td}, clear=False):
            rc = run_desktop_app(host="127.0.0.1", port=0, portable=True, auto_scan=True, lens="buyer", browser_mode=True)
        self.assertEqual(rc, 0)
        launched_cmd = popen_mock.call_args[0][0]
        self.assertTrue(any("session=DESK-AUTO-1&lens=buyer" in arg for arg in launched_cmd))


if __name__ == "__main__":
    unittest.main()
