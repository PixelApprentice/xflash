import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xflash.analysis import analyze_snapshot
from xflash.collectors import CommandResult, LinuxCollector, WindowsCollector, get_collector
from xflash.desktop import find_app_browser, install_desktop_shortcut

FIXTURES = Path(__file__).parent / "fixtures" / "macos"


class PlatformTests(unittest.TestCase):
    def test_dispatch(self):
        for system, name in [("Windows", "WindowsCollector"), ("Linux", "LinuxCollector"),
                             ("Darwin", "MacOSCollector"), ("Other", "UnsupportedCollector")]:
            with self.subTest(system=system), patch("platform.system", return_value=system):
                self.assertEqual(type(get_collector()).__name__, name)

    def mac(self, fixture):
        raw = (FIXTURES / (fixture + ".json")).read_text()
        fields = dict(args=[], duration_seconds=0, stdout=raw, stderr="", returncode=0)
        if fixture in ("unsupported", "permission_denied", "timed_out"):
            fields.update(json.loads(raw), stdout="")
        with patch("platform.system", return_value="Darwin"), patch(
            "xflash.collectors.macos.safe_exec", return_value=CommandResult(**fields)
        ) as run:
            result = get_collector().collect_snapshot({"ram_gib": 16})
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0][0], "/usr/sbin/system_profiler")
            return result

    def test_mac(self):
        s = self.mac("success")
        self.assertNotIn("discard", json.dumps(s))
        self.assertEqual(s["inspection"]["platform"], "macos")
        self.assertEqual(s["memory"]["total_bytes"], 16 * 2**30)
        self.assertEqual(s["battery"]["cycle_count"], 0)
        self.assertEqual(s["battery"]["reported_maximum_capacity_pct"], 93)
        self.assertNotIn("design_capacity_mwh", s["battery"])
        self.assertEqual(analyze_snapshot(s)["coverage"]["battery_capacity"], "inconclusive")
        self.assertEqual(analyze_snapshot(s)["coverage"]["memory_capacity_claim"], "passed")
        from xflash.cli_ui import format_terminal_report
        rendered = format_terminal_report(s, analyze_snapshot(s), False)
        self.assertIn("93%", rendered)
        self.assertIn("0 cycles", rendered)
        from xflash.tui.adapter import to_session
        self.assertIn("battery", to_session(s, analyze_snapshot(s)).pages)
        partial = self.mac("partial")
        self.assertEqual(partial["cpu"]["model"], "Intel Core i5")
        self.assertIsNone(partial["battery"])

    def test_mac_failures(self):
        for state in ("permission_denied", "unsupported", "timed_out", "parse_error"):
            with self.subTest(state=state):
                s = self.mac("malformed" if state == "parse_error" else state)
                self.assertEqual(s["system"]["availability"], state)
                self.assertIsNone(s["memory"]["total_gib"])
                self.assertEqual(analyze_snapshot(s)["coverage"]["memory_capacity_claim"], "inconclusive")

    def test_macos_desktop(self):
        browser = find_app_browser("darwin", isfile_fn=lambda path: path.startswith("/Applications/Google Chrome.app/"))
        self.assertIsNotNone(browser)
        with tempfile.TemporaryDirectory() as tmp:
            dest = install_desktop_shortcut(platform_name="darwin", home_dir=Path(tmp))
            self.assertEqual(dest.suffix, ".command")
            self.assertIn("desktop", dest.read_text())

    def test_linux_arm_minimal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "firmware/devicetree/base"
            tree.mkdir(parents=True)
            (tree / "model").write_bytes(b"Example Board\x00")
            (root / "cpuinfo").write_text("processor: 0\nProcessor: ARMv7\nprocessor: 1\n")
            (root / "meminfo").write_text("MemTotal: 4 MB\nMemAvailable: 0 kB\n")
            c = LinuxCollector(root, root, root, root)
            self.assertEqual(c.collect_system()["model"], "Example Board")
            self.assertEqual(c.collect_cpu()["model"], "ARMv7")
            self.assertIsNone(c.collect_cpu()["cores"])
            self.assertIsNone(c.collect_memory()["total_bytes"])
            self.assertEqual(c.collect_memory()["available_bytes"], 0)

    def test_linux_unprivileged(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp) / "block/nvme0n1"
            disk.mkdir(parents=True)
            (disk / "size").write_text("1024")
            denied = CommandResult([], 126, "", "Permission denied", 0)
            with patch("xflash.collectors.linux.safe_exec", return_value=denied) as run:
                drive = LinuxCollector(tmp).collect_storage()["devices"][0]
                self.assertTrue(all(c.args[0][0] in ("smartctl", "nvme") for c in run.call_args_list))
                self.assertEqual(drive["health_availability"], "permission_denied")

    def test_windows_partial_storage(self):
        c = WindowsCollector()
        with patch.object(c, "_ps", side_effect=[[{"DeviceID": "PHYSICALDRIVE3"}],
                                                 [{"DeviceId": "0", "Temperature": 39}]]):
            storage = c.collect_storage()
        d = storage["devices"][0]
        self.assertIsNone(d["temperature_c"])
        self.assertIsNone(d["capacity_bytes"])
        coverage = analyze_snapshot({"storage": storage})["coverage"]
        for key in ("storage_integrity", "nvme_endurance", "nvme_critical_warning", "storage_self_test"):
            self.assertNotEqual(coverage[key], "passed")

    def test_windows_missing_memory(self):
        c = WindowsCollector(executor=lambda args, timeout: CommandResult(args, 126, "", "", 0))
        self.assertIsNone(c.probe_host_specs()["memory"]["total_gib"])

    def test_global_portable_reaches_subcommand(self):
        from xflash.cli import build_parser
        for cmd in ("desktop", "serve", "scan", "auto"):
            self.assertTrue(build_parser().parse_args(["--portable", cmd]).portable)

    @unittest.skipUnless(Path("/bin/sh").exists(), "POSIX shell")
    def test_portable_launcher_selects_host_runtime(self):
        import os
        import shutil
        import subprocess
        with tempfile.TemporaryDirectory(prefix="Xflash test ") as tmp:
            base = Path(tmp)
            shutil.copy(Path(__file__).parents[1] / "run-portable.sh", base)
            for name, body in [("uname", 'echo Darwin'), ("xflash-linux-x86_64", "exit 42")]:
                script = base / name
                script.write_text("#!/bin/sh\n" + body + "\n")
                script.chmod(0o755)
            (base / "src/xflash").mkdir(parents=True)
            (base / "src/xflash/__init__.py").touch()
            (base / "src/xflash/cli.py").write_text(
                'import os,sys; print(os.environ["XFLASH_PORTABLE_DIR"], *sys.argv[1:])')
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"])
            env.pop("XFLASH_PYTHON", None)
            res = subprocess.run(["/bin/sh", str(base / "run-portable.sh"), "--auto", "--claim-model", "Test Mac"],
                                 env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn(f"{base.resolve()} auto --portable --claim-model Test Mac", res.stdout)

    def test_tui_uses_actual_sensor_values_without_default_hardware(self):
        from xflash.tui.adapter import to_session
        snap = {"storage": {"devices": [{"capacity_bytes": 1000}]}, "fans": {"fans": []},
                "cpu": {"availability": "unsupported"}}
        session = to_session(snap, analyze_snapshot(snap))
        self.assertNotIn("thermal", session.pages)
        self.assertNotIn("Storage drive is healthy", str(session.pages["storage"]))
        self.assertNotIn("/dev/nvme", str(session.pages["storage"]))
        snap.update(fans={"fans": [{"rpm": 1250}]}, thermals={"cpu_temp_c": 43})
        session = to_session(snap, analyze_snapshot(snap))
        self.assertIn("1,250 rpm", str(session.pages["thermal"]))
        self.assertIn("43 °C", str(session.pages["thermal"]))

    def test_packaging_is_checkout_independent(self):
        spec = (Path(__file__).parents[1] / "xflash.spec").read_text()
        self.assertIn("SPECPATH", spec)
        self.assertIn("xflash.collectors.macos", spec)
