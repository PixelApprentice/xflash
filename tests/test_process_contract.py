"""Process contract tests for Xflash CLI and TUI subprocess execution.

Validates exit codes, non-TTY stdio piping, --plain / --once rendering,
--version reporting, and signal handling in real child processes.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
SAMPLE = ROOT / "examples" / "sample_session.json"


def _run_xflash(*args: str, input_data: str | None = None, timeout: float = 15.0) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(SRC), env.get("PYTHONPATH", "")]).strip(os.pathsep)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return subprocess.run(
        [sys.executable, "-m", "xflash", *args],
        cwd=str(ROOT),
        env=env,
        input=input_data,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


class ProcessContractTests(unittest.TestCase):
    def test_portable_entrypoint_keeps_subcommand(self):
        proc = subprocess.run([sys.executable, str(ROOT / "run.py"), "--portable", "tui", "--once", "help",
                               "--ascii", "--no-color"], capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"portable (local files)", proc.stdout)

    def test_version_flag_exits_zero(self):
        proc = _run_xflash("--version")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("xflash", proc.stdout.lower())

    def test_help_flags_exit_zero(self):
        for args in (("--help",), ("tui", "--help"), ("scan", "--help")):
            proc = _run_xflash(*args)
            self.assertEqual(proc.returncode, 0, f"{args}: {proc.stderr}")
            self.assertIn("xflash", proc.stdout.lower())

    def test_invalid_arguments_propagate_exit_code_two(self):
        proc = _run_xflash("definitely-invalid-subcommand")
        self.assertEqual(proc.returncode, 2)

        proc_tui = _run_xflash("tui", "--definitely-unknown-flag")
        self.assertEqual(proc_tui.returncode, 2)

    def test_missing_snapshot_file_exits_nonzero(self):
        proc = _run_xflash("analyze", "/nonexistent/xflash_missing_snapshot.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("unable to read", proc.stderr.lower())

    def test_high_risk_snapshot_exits_with_code_one(self):
        high_risk = {
            "inspection": {"id": "CONTRACT-HIGH-001"},
            "system": {"vendor": "TestCorp", "model": "ContractBook"},
            "battery": {"design_capacity_mwh": 50000, "full_charge_capacity_mwh": 20000, "cycle_count": 20},
            "claims": {"ram_gib": 32},
            "memory": {"total_bytes": 8 * 1024 ** 3},
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
            json.dump(high_risk, fh)
            snap_path = fh.name
        try:
            proc = _run_xflash("scan", snap_path, "--format", "json")
            self.assertEqual(proc.returncode, 1, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertIn(payload["risk_state"], ("high", "high_risk", "critical"))
        finally:
            os.unlink(snap_path)

    def test_tui_once_rules_and_help_in_subprocess(self):
        for screen_name in ("rules", "help", "home"):
            proc = _run_xflash("tui", str(SAMPLE), "--once", screen_name, "--no-color", "--ascii", "--width", "120", "--height", "36")
            self.assertEqual(proc.returncode, 0, f"{screen_name}: {proc.stderr}")
            lines = proc.stdout.rstrip("\n").split("\n")
            self.assertEqual(len(lines), 36, f"{screen_name}: expected 36 lines")
            self.assertEqual(proc.stderr, "")

    def test_tui_plain_and_non_tty_pipe_without_terminal_errors(self):
        for extra in (("--plain", "--no-color"), ()):
            proc = _run_xflash("tui", str(SAMPLE), *extra)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("BAT", proc.stdout)
            self.assertIn("SSD", proc.stdout)
            self.assertNotIn("termios", proc.stderr.lower())
            self.assertNotIn("traceback", proc.stderr.lower())

    @unittest.skipIf(os.name == "nt", "POSIX PTY/SIGINT test")
    def test_interactive_pty_handles_sigint_and_restores_terminal(self):
        import pty
        import select

        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join([str(SRC), env.get("PYTHONPATH", "")]).strip(os.pathsep)
        env["TERM"] = "xterm-256color"
        env["PYTHONIOENCODING"] = "utf-8"

        master, slave = pty.openpty()
        proc = subprocess.Popen(
            [sys.executable, "-m", "xflash", "tui", str(SAMPLE)],
            cwd=str(ROOT),
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)

        buf = b""
        try:
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline and b"\x1b[?1049h" not in buf:
                if select.select([master], [], [], 0.05)[0]:
                    try:
                        buf += os.read(master, 65536)
                    except OSError:
                        break
            self.assertIn(b"\x1b[?1049h", buf, "TUI should enter alternate screen")

            proc.send_signal(signal.SIGINT)
            rc = proc.wait(timeout=5.0)
            while select.select([master], [], [], 0.1)[0]:
                try:
                    chunk = os.read(master, 65536)
                    if not chunk:
                        break
                    buf += chunk
                except OSError:
                    break

            self.assertEqual(rc, 0, "SIGINT should exit cleanly without crashing")
            self.assertIn(b"\x1b[?1049l", buf, "alternate screen should be restored on SIGINT")
            self.assertIn(b"\x1b[?25h", buf, "cursor should be restored on SIGINT")
        finally:
            try:
                os.close(master)
            except OSError:
                pass
            if proc.poll() is None:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    unittest.main()
