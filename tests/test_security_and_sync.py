"""Cybersecurity, privacy redaction, concurrency, and TUI<->Web sync tests."""
from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile

from xflash.analysis import analyze_snapshot
from xflash.cli import _collect_live_or_fallback
from xflash.db import Database
from xflash.presentation import redact_sensitive, sanitize_session_id
from xflash.report import to_html, to_json
from xflash.tui import real
from xflash.web.server import create_server


class SecurityAndPrivacyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_db = NamedTemporaryFile(suffix=".sqlite3", delete=False)
        cls.temp_db.close()
        cls.db = Database(cls.temp_db.name)
        cls.server = create_server(host="127.0.0.1", port=0, db=cls.db)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        Path(cls.temp_db.name).unlink(missing_ok=True)

    def _req(self, path: str, method: str = "GET", body: bytes | None = None, headers: dict[str, str] | None = None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers), err.read()

    def test_cors_blocks_non_loopback_origin_and_allows_loopback(self):
        status, headers, _ = self._req("/api/health", headers={"Origin": "https://evil.example.com"})
        self.assertEqual(status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

        status_ok, headers_ok, _ = self._req("/api/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(status_ok, 200)
        self.assertEqual(headers_ok.get("Access-Control-Allow-Origin"), "http://localhost:5173")

    def test_dns_rebinding_host_and_cross_site_csrf_blocked(self):
        status_host, _, _ = self._req("/api/health", headers={"Host": "evil.attacker.com:8080"})
        self.assertEqual(status_host, 403)

        status_csrf, _, _ = self._req(
            "/api/parse-listing",
            method="POST",
            body=b'{"text": "16GB"}',
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(status_csrf, 403)

    def test_security_headers_present_on_html_and_api(self):
        status, headers, _ = self._req("/")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))

    def test_input_validation_rejects_nan_invalid_status_and_oversized_payload(self):
        status_nan, _, _ = self._req(
            "/api/benchmark/cpu-pulse",
            method="POST",
            body=b'{"duration": NaN}',
        )
        self.assertEqual(status_nan, 400)

        # Create a valid session first
        snap = {"inspection": {"id": "SEC-TEST-1"}, "battery": None, "storage": {"devices": []}}
        status_create, _, _ = self._req(
            "/api/inspect/snapshot",
            method="POST",
            body=json.dumps({"snapshot": snap}).encode("utf-8"),
        )
        self.assertEqual(status_create, 201)

        status_bad_enum, _, _ = self._req(
            "/api/sessions/SEC-TEST-1/manual",
            method="POST",
            body=b'{"check_name": "keyboard_response", "status": "hacked"}',
        )
        self.assertEqual(status_bad_enum, 400)

        status_oversize, _, _ = self._req(
            "/api/inspect/snapshot",
            method="POST",
            body=b"{}",
            headers={"Content-Length": str(6 * 1024 * 1024)},
        )
        self.assertEqual(status_oversize, 413)

    def test_session_id_sanitization_blocks_path_traversal(self):
        self.assertEqual(sanitize_session_id("../..", fallback="SAFE"), "SAFE")
        cleaned = sanitize_session_id("../../etc/passwd")
        self.assertNotIn("/", cleaned)
        self.assertNotIn("..", cleaned)
        self.assertEqual(cleaned, "etc_passwd")

        malicious = {"inspection": {"id": "../../etc/passwd"}, "battery": None, "storage": {"devices": []}}
        sid = self.db.save_session(malicious, analyze_snapshot(malicious))
        self.assertNotIn("/", sid)
        self.assertNotIn("..", sid)

    def test_privacy_redaction_in_reports_and_cli_fallback(self):
        report = {
            "report_schema_version": "1.0",
            "inspection_id": "PRIV-1",
            "generated_by": "xflash/3.1.0",
            "risk_state": "review",
            "finding_count": 1,
            "findings": [{
                "code": "TEST_FINDING",
                "severity": "warning",
                "component": "system",
                "title": "Check",
                "details": "Details",
                "evidence": {"serial_number": "SECRET123", "mac_address": "AA:BB:CC:DD:EE:FF", "hostname": "alice-laptop"},
                "recommended_action": "Verify",
            }],
            "limitations": [],
        }
        redacted_json = to_json(report)
        redacted_html = to_html(report)
        for secret in ("SECRET123", "AA:BB:CC:DD:EE:FF", "alice-laptop"):
            self.assertNotIn(secret, redacted_json)
            self.assertNotIn(secret, redacted_html)
        self.assertEqual(redact_sensitive({"uuid": "abc", "model": "T14"}), {"uuid": "(redacted)", "model": "T14"})

        # CLI fallback must never leak hostname via platform.node()
        from unittest import mock
        with mock.patch("xflash.collectors.get_collector", side_effect=RuntimeError("no probe")):
            with mock.patch("platform.node", return_value="PRIVATE-HOST-NAME"):
                fallback_snap = _collect_live_or_fallback({})
        self.assertNotEqual(fallback_snap["system"]["vendor"], "PRIVATE-HOST-NAME")

        # Database persistence & /api/sessions/<id> must also redact sensitive fields
        sensitive_snap = {
            "inspection": {"id": "DB-PRIV-1"},
            "system": {"model": "ThinkPad T14", "serial_number": "SN-SECRET-999", "system_uuid": "UUID-SECRET-999", "machine_id": "MID-999"},
            "network": {"adapters": [{"interface": "wlan0", "mac_address": "11:22:33:44:55:66"}]},
            "battery": None,
            "storage": {"devices": [{"model": "NVMe", "nguid": "NGUID-999"}]},
        }
        status_p, _, body_p = self._req(
            "/api/inspect/snapshot",
            method="POST",
            body=json.dumps({"snapshot": sensitive_snap}).encode("utf-8"),
        )
        self.assertEqual(status_p, 201)
        status_g, _, body_g = self._req("/api/sessions/DB-PRIV-1")
        self.assertEqual(status_g, 200)
        for payload in (body_p.decode("utf-8"), body_g.decode("utf-8")):
            for secret in ("SN-SECRET-999", "UUID-SECRET-999", "11:22:33:44:55:66", "MID-999", "NGUID-999"):
                self.assertNotIn(secret, payload)

        # Standalone HTML report embeds offline CSP
        self.assertIn('http-equiv="Content-Security-Policy"', redacted_html)
        self.assertIn("default-src 'none'", redacted_html)

    def test_content_type_chunked_lite_csp_and_sse_cap(self):
        # Non-JSON Content-Type on POST with body is rejected
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/parse-listing",
            data=b'{"text": "16GB"}',
            method="POST",
            headers={"Content-Type": "text/plain"},
        )
        try:
            urllib.request.urlopen(req, timeout=5)
            self.fail("Expected HTTP 415 for text/plain POST")
        except urllib.error.HTTPError as err:
            self.assertEqual(err.code, 415)

        # Transfer-Encoding: chunked rejected
        req_chunk = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/parse-listing",
            data=b'{"text": "16GB"}',
            method="POST",
            headers={"Content-Type": "application/json", "Transfer-Encoding": "chunked"},
        )
        try:
            urllib.request.urlopen(req_chunk, timeout=5)
            self.fail("Expected HTTP 400 for Transfer-Encoding")
        except urllib.error.HTTPError as err:
            self.assertEqual(err.code, 400)

        # /lite CSP does not allow unsafe-inline script execution
        status_lite, headers_lite, _ = self._req("/lite")
        self.assertEqual(status_lite, 200)
        csp_lite = headers_lite.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self'", csp_lite)
        self.assertNotIn("script-src 'self' 'unsafe-inline'", csp_lite)

        # EventBroker enforces bounded SSE subscriber limit
        from xflash.web.server import EventBroker, MAX_SSE_CLIENTS
        broker = EventBroker()
        queues = [broker.subscribe() for _ in range(MAX_SSE_CLIENTS)]
        self.assertTrue(all(q is not None for q in queues))
        self.assertIsNone(broker.subscribe())
        for q in queues:
            if q is not None:
                broker.unsubscribe(q)

    def test_terminal_escape_injection_and_portable_export_containment(self):
        from tempfile import TemporaryDirectory
        from unittest import mock
        from xflash.cli_ui import format_terminal_report
        from xflash.presentation import sanitize_terminal_text
        from xflash.tui.adapter import to_session

        dirty = "ThinkPad\x1b]0;pwned\x07\x1b[31mEvil\x08"
        cleaned = sanitize_terminal_text(dirty)
        self.assertNotIn("\x1b", cleaned)
        self.assertNotIn("\x07", cleaned)
        self.assertNotIn("\x08", cleaned)
        self.assertIn("ThinkPad", cleaned)
        self.assertIn("Evil", cleaned)

        evil_snap = {
            "inspection": {"id": "ESC-\x1b[2J1"},
            "system": {"vendor": "ACME\x1b]2;bad\x07", "model": dirty},
            "battery": None,
            "storage": {"devices": []},
        }
        rep = analyze_snapshot(evil_snap)
        cli_out = format_terminal_report(evil_snap, rep, use_color=False)
        self.assertNotIn("\x1b", cli_out)
        self.assertNotIn("\x07", cli_out)

        tui_sess = to_session(evil_snap, rep)
        self.assertNotIn("\x1b", tui_sess.title)
        self.assertNotIn("\x1b", tui_sess.id)

        # Portable TUI export must stay inside xflash_reports/
        with TemporaryDirectory() as td:
            outside = str(Path(td) / "escape.json")
            with mock.patch("xflash.db.get_reports_dir", return_value=Path(td) / "xflash_reports"):
                backend = real.RealBackend(portable=True)
                with self.assertRaises(real.NotSupported):
                    backend.export(tui_sess, "json", outside)

    def test_controlled_workload_and_fan_profile_require_explicit_consent(self):
        from unittest.mock import patch
        with patch("xflash.web.server.get_collector") as collector, patch(
            "xflash.web.server.run_cpu_pulse", return_value={"status": "mock"}
        ) as pulse:
            change = collector.return_value.set_fan_profile
            change.return_value = {"success": True}
            for path, payload in (
                ("/api/benchmark/cpu-pulse", {"duration": 5}),
                ("/api/fan/profile", {"profile": "balanced"}),
            ):
                with self.subTest(path=path):
                    for invalid in ({}, {"consent": False}, {"consent": 1}, {"consent": "true"}):
                        status, _, body = self._req(path, method="POST", body=json.dumps(payload | invalid).encode())
                        self.assertEqual(status, 400)
                        self.assertIn("consent", body.decode())
                    status, _, _ = self._req(path, method="POST", body=json.dumps(payload | {"consent": True}).encode())
                    self.assertEqual(status, 200)
            pulse.assert_called_once()
            change.assert_called_once_with("balanced")

    def test_cli_blocks_non_loopback_host_without_allow_remote(self):
        from xflash.cli import main as cli_main
        rc = cli_main(["serve", "--host", "0.0.0.0", "--no-browser"])
        self.assertEqual(rc, 2)
        rc = cli_main(["desktop", "--host", "0.0.0.0", "--no-browser"])
        self.assertEqual(rc, 2)

    def test_auto_direction_preserves_missing_measurements(self):
        from xflash.cli import _build_auto_direction
        report = analyze_snapshot({
            "inspection": {"id": "MISSING-EVIDENCE"},
            "battery": None,
            "storage": {"devices": [{"model": "unknown", "capacity_bytes": 1}]},
        })
        _, steps = _build_auto_direction({"storage": {"devices": [{"capacity_bytes": 1}]}}, report)
        text = "\n".join(steps)
        self.assertIn("Insufficient evidence", text)
        self.assertIn("media-error evidence was unavailable", text)
        self.assertIn("thermal/throttling test was not run", text)

    def test_system_powershell_precedes_path(self):
        import ntpath
        from unittest import mock
        from xflash.collectors.windows import _find_powershell

        expected = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
        # The collector is also unit-tested on POSIX hosts; preserve Windows
        # path semantics instead of letting os.path.join produce mixed slashes.
        with mock.patch.dict("os.environ", {"SystemRoot": r"C:\Windows"}):
            with mock.patch("xflash.collectors.windows.os.path.join", side_effect=ntpath.join):
                with mock.patch("os.path.isfile", side_effect=lambda path: path == expected):
                    with mock.patch("shutil.which", return_value=r"C:\evil\powershell.exe"):
                        self.assertEqual(_find_powershell(), expected)


class ConcurrencyAndSyncTests(unittest.TestCase):
    def test_concurrent_manual_checks_never_lose_updates(self):
        with NamedTemporaryFile(suffix=".sqlite3", delete=False) as tf:
            db_path = Path(tf.name)
        try:
            db = Database(db_path)
            snap = {"inspection": {"id": "CONC-1"}, "battery": None, "storage": {"devices": []}}
            db.save_session(snap, analyze_snapshot(snap))

            errors = []

            def worker(idx: int):
                try:
                    db.record_manual_check("CONC-1", f"check_{idx}", "passed", f"note {idx}")
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(16)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            self.assertEqual(errors, [])
            checks = db.get_manual_checks("CONC-1")
            self.assertEqual(len(checks), 16)
        finally:
            db_path.unlink(missing_ok=True)

    def test_sse_stream_and_latest_session_endpoint(self):
        with NamedTemporaryFile(suffix=".sqlite3", delete=False) as tf:
            db_path = Path(tf.name)
        db = Database(db_path)
        srv = create_server(host="127.0.0.1", port=0, db=db)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            received = []
            connected = threading.Event()

            def listen():
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/events", timeout=5) as resp:
                    for _ in range(10):
                        line = resp.readline().decode("utf-8", errors="replace")
                        received.append(line)
                        if ": connected" in line:
                            connected.set()
                        if "SYNC-TEST-1" in line:
                            break

            lt = threading.Thread(target=listen, daemon=True)
            lt.start()
            self.assertTrue(connected.wait(timeout=3), "SSE client did not connect in time")

            snap = {"inspection": {"id": "SYNC-TEST-1"}, "battery": None, "storage": {"devices": []}}
            db.save_session(snap, analyze_snapshot(snap), operator_notes="TUI sync")
            lt.join(timeout=3)
            self.assertTrue(any("SYNC-TEST-1" in line for line in received), f"SSE missed event: {received}")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/sessions/latest", timeout=5) as resp:
                latest = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(latest["id"], "SYNC-TEST-1")
        finally:
            srv.shutdown()
            srv.server_close()
            db_path.unlink(missing_ok=True)

    def test_tui_serve_persists_active_session_and_builds_handoff_url(self):
        from unittest import mock
        snap = {"inspection": {"id": "TUI-HANDOFF-1"}, "battery": None, "storage": {"devices": []}}
        rep = analyze_snapshot(snap)
        tui_sess = real.to_session(snap, rep)
        saved = []
        with mock.patch.object(real, "_save_db", side_effect=lambda s, r, p: saved.append(s["inspection"]["id"]) or "db"):
            with mock.patch.object(real, "_run_server", side_effect=lambda *a, **kw: None):
                backend = real.RealBackend()
                url = backend.serve(port=18766, session=tui_sess, lens="pixel")
                if backend._server:
                    backend._server.join(1)
        self.assertEqual(saved, ["TUI-HANDOFF-1"])
        self.assertEqual(url, "http://127.0.0.1:18766/?session=TUI-HANDOFF-1&lens=buyer")


if __name__ == "__main__":
    unittest.main()
