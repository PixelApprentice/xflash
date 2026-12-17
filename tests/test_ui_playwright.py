"""Automated end-to-end tests for the Xflash Hardware Diagnostics UI using Playwright."""
import re
import threading
import unittest
from pathlib import Path
from tempfile import NamedTemporaryFile

try:
    from playwright.sync_api import expect, sync_playwright
except ModuleNotFoundError as exc:
    if exc.name != "playwright":
        raise
    raise unittest.SkipTest("Optional browser tests require Playwright and Chromium") from exc

from xflash.db import Database
from xflash.web.server import create_server

TEST_HOST = "127.0.0.1"
TEST_PORT = 8923
SAMPLE_SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "examples" / "sample_session.json"


class UITestsPlaywright(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_db = NamedTemporaryFile(suffix=".sqlite3", delete=False)
        cls.temp_db.close()
        cls.db = Database(cls.temp_db.name)

        cls.server = create_server(host=TEST_HOST, port=TEST_PORT, db=cls.db)
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        Path(cls.temp_db.name).unlink(missing_ok=True)

    def setUp(self):
        self.page = self.browser.new_page()
        self.external_urls = []
        self.console_errors = []

        def _check_request(req):
            url = req.url
            if not (
                url.startswith(f"http://{TEST_HOST}:{TEST_PORT}")
                or url.startswith("data:")
                or url.startswith("blob:")
            ):
                self.external_urls.append(url)

        self.page.on("request", _check_request)
        self.page.on("pageerror", lambda err: self.console_errors.append(str(err)))

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.external_urls, [], f"Unexpected external network requests: {self.external_urls}")
        self.assertEqual(self.console_errors, [], f"Unexpected uncaught page errors: {self.console_errors}")

    def test_dashboard_loads_offline_with_branding_and_zero_external_requests(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")
        self.assertIn("Xflash", self.page.title())

        self.assertTrue(self.page.locator(".x-brand").is_visible())
        self.assertTrue(self.page.locator("#appModeBadge").is_visible())
        expect(self.page.locator("#appModeBadge")).to_contain_text(re.compile(r"SYSTEM|PORTABLE"), timeout=5000)
        for label in ("Diagnostics", "Storage", "Claims", "Ports", "Screen", "Audio", "Input", "Cooling", "OS", "History", "Safety"):
            self.assertTrue(self.page.locator(".x-dock").get_by_role("link", name=label, exact=True).is_visible())

    def test_buyer_vs_expert_lens_differences(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")
        self.page.wait_for_selector(".x-lens-buyer")

        # Buyer defaults: purchase-oriented copy + offline listing paste parser + no Expert dock Hardware link
        self.assertEqual(self.page.locator("h1").inner_text(), "Check before you pay")
        self.assertTrue(self.page.locator("#listingPasteInputMain").is_visible())
        self.assertEqual(self.page.locator(".x-dock").get_by_role("link", name="Hardware").count(), 0)

        # Switch to Expert lens
        self.page.click("#expertLensBtn")
        self.page.wait_for_selector(".x-lens-expert")
        self.assertEqual(self.page.locator("h1").inner_text(), "Inspection console")
        self.assertEqual(self.page.locator("#listingPasteInputMain").count(), 0)
        self.assertTrue(self.page.locator(".x-dock").get_by_role("link", name="Hardware").is_visible())

        # Switch back to Buyer lens
        self.page.click("#buyerLensBtn")
        self.page.wait_for_selector(".x-lens-buyer")
        self.assertEqual(self.page.locator("h1").inner_text(), "Check before you pay")

    def test_auto_detect_specs_query(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")
        self.page.fill("#claimModel", "Seller Claimed Model")
        self.page.click("#autoDetectBtn")
        self.page.wait_for_selector("#probedSpecsBox", state="visible", timeout=8000)

        # Auto-detect displays detected hardware separately and never overwrites seller claims
        self.assertEqual(self.page.locator("#claimModel").input_value(), "Seller Claimed Model")
        self.assertIn("Memory Gib", self.page.locator("#probedSpecsBox").inner_text())

    def test_listing_parser_snapshot_import_bargaining_and_checklist(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")

        # 1. Offline listing parser populates seller claims & asking price
        self.page.fill("#listingPasteInputMain", "ThinkPad T14 Gen 2 i7-1165G7 16GB RAM 512GB SSD $450")
        self.page.click("#extractSpecsBtnMain")
        expect(self.page.locator("#claimRam")).to_have_value("16", timeout=5000)

        self.assertEqual(self.page.locator("#claimRam").input_value(), "16")
        self.assertEqual(self.page.locator("#claimStorage").input_value(), "512")
        self.assertEqual(self.page.locator("#claimPrice").input_value(), "450")
        self.assertIn("ThinkPad T14", self.page.locator("#claimModel").input_value())

        # 2. Import real synthetic JSON fixture (examples/sample_session.json)
        self.page.locator("#snapshotFileInput").set_input_files(str(SAMPLE_SNAPSHOT_PATH))
        self.page.wait_for_selector("#sessionResults", state="visible", timeout=8000)
        self.assertTrue(self.page.locator("#verdictBanner").is_visible())
        self.assertIn("Synthetic JSON fixture", self.page.locator("#verdictBanner").inner_text())

        # 3. Buyer mode bargaining advice card renders real /api/bargaining-advice output
        self.page.wait_for_selector("#bargainingAdviceCard", state="visible", timeout=5000)
        self.assertTrue(self.page.locator("#bargainingAdviceSummary").is_visible())
        self.assertGreater(self.page.locator("#bargainingAdviceList li").count(), 0)

        # 4. Buyer 3-part finding cards show "Why it matters" and hide internal rule codes
        self.assertGreater(self.page.locator(".x-finding").count(), 0)
        first_finding_text = self.page.locator(".x-finding").first.inner_text()
        self.assertIn("why it matters", first_finding_text.lower())
        self.assertNotIn("BATTERY_CAPACITY_DEGRADATION", first_finding_text)

        # 5. Physical checklist persists via POST /api/sessions/<id>/manual
        pass_btn = self.page.locator("#buyer-physical-checks button", has_text="Passed").first
        pass_btn.click()
        self.page.wait_for_timeout(300)
        self.assertIn("x-selected", pass_btn.get_attribute("class") or "")

    def test_expert_telemetry_workbench_and_exports(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")
        self.page.click("#expertLensBtn")
        self.page.wait_for_selector(".x-lens-expert")

        self.page.locator("#snapshotFileInput").set_input_files(str(SAMPLE_SNAPSHOT_PATH))
        self.page.wait_for_selector("#sessionResults", state="visible", timeout=8000)

        # Expert shows rule codes and Evidence & source toggle
        findings_text = self.page.locator(".x-findings-list").inner_text()
        self.assertIn("BATTERY_CAPACITY_DEGRADATION", findings_text)
        self.page.locator(".x-evidence-toggle").first.click()
        self.assertTrue(self.page.locator(".x-finding pre.x-code").first.is_visible())

        # Claims diff tab
        self.page.click("#result-tab-comparison")
        self.assertGreater(self.page.locator(".x-table tbody tr").count(), 0)

        # Coverage tab
        self.page.click("#result-tab-coverage")
        self.assertIn("battery_capacity", self.page.locator("#result-panel").inner_text())

        # Telemetry workbench tab & register filter
        self.page.click("#result-tab-telemetry")
        self.page.wait_for_selector("#expertTelemetryWorkbench", state="visible")
        self.assertIn("System & DMI firmware", self.page.locator("#expertTelemetryWorkbench").inner_text())
        self.assertIn("Storage SMART & NVMe registers", self.page.locator("#expertTelemetryWorkbench").inner_text())

        # Export links present for HTML and JSON in Expert mode
        self.assertTrue(self.page.locator(".x-export-bar a", has_text="HTML").is_visible())
        self.assertTrue(self.page.locator(".x-export-bar a", has_text="JSON").is_visible())

    def test_interactive_tools_suite(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")

        # 1. Screen Studio
        self.page.locator(".x-dock").get_by_role("link", name="Screen").click()
        self.page.wait_for_selector("#launchScreenTestBtn", state="visible")
        self.assertEqual(self.page.locator(".x-contrast-step").count(), 16)
        self.assertTrue(self.page.locator("#checkerboardCanvas").is_visible())
        self.assertTrue(self.page.locator("#ufoCanvas").is_visible())
        self.assertTrue(self.page.locator("#ufoHzText").is_visible())

        self.page.click("#launchScreenTestBtn")
        self.page.wait_for_selector("#screenTestOverlay", state="visible")
        self.page.click("#screenTestOverlay")
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(150)
        self.assertEqual(self.page.locator("#screenTestOverlay").count(), 0)

        # 2. Audio & Camera Studio (check Expert frequency slider too)
        self.page.locator(".x-dock").get_by_role("link", name="Audio").click()
        self.page.wait_for_selector("#playToneBtn", state="visible")
        self.page.click("#expertLensBtn")
        self.assertIn("Hz", self.page.locator("#audioFreqVal").inner_text())
        self.page.click("#playToneBtn")
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.locator("#playToneBtn").inner_text().strip(), "Stop tone")
        self.page.click("#playToneBtn")
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.locator("#playToneBtn").inner_text().strip(), "Play tone")

        # 3. Input & Trackpad Studio
        self.page.locator(".x-dock").get_by_role("link", name="Input").click()
        canvas = self.page.locator("#trackpadCanvas")
        canvas.wait_for(state="visible")
        canvas.scroll_into_view_if_needed()
        canvas.click(position={"x": 50, "y": 50})
        self.page.wait_for_timeout(150)
        event_text = self.page.locator("#trackpadLastEvent").inner_text()
        self.assertIn("at", event_text)

        self.page.keyboard.press("KeyA")
        self.page.keyboard.press("KeyS")
        self.page.keyboard.press("Space")
        self.page.wait_for_timeout(150)
        self.assertGreaterEqual(int(self.page.locator("#kbVerifiedCount").inner_text()), 3)
        self.assertIn("tested", self.page.locator("#kb-KeyA").get_attribute("class") or "")

        self.page.click("#kbResetBtn")
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.locator("#kbVerifiedCount").inner_text(), "0")

    def test_ports_cooling_os_history_and_command_palette(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")

        # Ports page
        self.page.locator(".x-dock").get_by_role("link", name="Ports").click()
        self.page.wait_for_selector("#usbPortsList", state="visible")
        self.assertTrue(self.page.locator("#refreshPortsBtn").is_visible())

        # Cooling page
        self.page.locator(".x-dock").get_by_role("link", name="Cooling").click()
        self.page.wait_for_selector("#runPulseBtn", state="visible")
        self.assertTrue(self.page.locator("#refreshFansBtn").is_visible())
        self.assertTrue(self.page.locator("#runPulseBtn").is_disabled())

        # OS page
        self.page.locator(".x-dock").get_by_role("link", name="OS", exact=True).click()
        self.page.wait_for_selector("h1", state="visible")
        self.assertEqual(self.page.locator("h1").inner_text(), "OS")

        # History page
        self.page.locator(".x-dock").get_by_role("link", name="History").click()
        self.page.wait_for_selector("#historyTableBody", state="visible")

        # Command palette shortcut jumps to Hardware profile
        self.page.keyboard.press("Control+k")
        self.page.wait_for_selector("#command-results", state="visible")
        self.page.locator("#command-results").get_by_role("option", name="Hardware profile").click()
        self.page.wait_for_timeout(150)
        self.assertEqual(self.page.locator("h1").inner_text(), "Hardware profile")

    def test_portable_mode_and_export(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")

        resp = self.page.request.get(f"http://{TEST_HOST}:{TEST_PORT}/api/health")
        self.assertTrue(resp.ok)
        health_data = resp.json()
        self.assertIn("portable_mode", health_data)
        self.assertIn("db_path", health_data)
        self.assertIn("reports_dir", health_data)

        self.page.locator("#snapshotFileInput").set_input_files(str(SAMPLE_SNAPSHOT_PATH))
        self.page.wait_for_selector("#sessionResults", state="visible", timeout=8000)

        save_btn = self.page.locator("#saveUsbReportBtn")
        self.assertTrue(save_btn.is_visible())
        save_btn.click()

        self.page.wait_for_selector("#saveUsbReportStatus", state="visible", timeout=5000)
        self.assertIn("Saved report:", self.page.locator("#saveUsbReportStatus").inner_text())

        reports_dir = Path(health_data["reports_dir"])
        html_files = list(reports_dir.glob("inspection-SYNTHETIC-DEMO-001*.html"))
        json_files = list(reports_dir.glob("inspection-SYNTHETIC-DEMO-001*.json"))
        self.assertGreater(len(html_files), 0)
        self.assertGreater(len(json_files), 0)

        for f in html_files + json_files:
            f.unlink(missing_ok=True)

    def test_lite_edition_loads_and_runs(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}/lite")
        self.assertIn("Xflash Lite", self.page.title())

        self.assertTrue(self.page.locator("#liteScanBtn").is_visible())
        self.assertTrue(self.page.locator("#quickSampleBtn").is_visible())
        self.assertTrue(self.page.locator("#quickScreenBtn").is_visible())

        self.page.click("#quickSampleBtn")
        self.page.wait_for_selector("#liteVerdictCard", state="visible")
        self.assertTrue(self.page.locator("#liteMetricsGrid").is_visible())
        self.assertTrue(self.page.locator("#liteComparisonCard").is_visible())
        self.assertIn("%", self.page.locator("#liteBatVal").text_content() or "")

    def test_lite_edition_auto_detect(self):
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}/lite")
        self.assertTrue(self.page.locator("#liteAutoDetectBtn").is_visible())
        self.page.click("#liteAutoDetectBtn")
        expect(self.page.locator("#listingPasteInput")).not_to_have_value("", timeout=8000)
        self.assertGreater(len(self.page.locator("#listingPasteInput").input_value()), 0)

    def test_live_inspection_spa_routes_and_certificate(self):
        # Missing asset returns 404 rather than index.html
        missing_resp = self.page.request.get(f"http://{TEST_HOST}:{TEST_PORT}/assets/does-not-exist.js")
        self.assertEqual(missing_resp.status, 404)

        # Direct navigation to SPA sub-route works via index.html fallback
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}/storage")
        self.page.wait_for_selector("h1", state="visible")
        self.assertEqual(self.page.locator("h1").inner_text(), "Storage")

        # Live hardware inspection from root
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")
        self.assertFalse(self.page.locator("#runLiveBtn").is_enabled())
        self.page.get_by_label(re.compile("authorized to inspect", re.IGNORECASE)).check()
        self.assertTrue(self.page.locator("#runLiveBtn").is_enabled())
        self.page.click("#runLiveBtn")
        self.page.wait_for_selector("#sessionResults", state="visible", timeout=15000)
        self.assertNotIn("Synthetic JSON fixture", self.page.locator("#verdictBanner").inner_text())

        # Buyer Certificate view
        self.page.locator(".x-export-bar a", has_text="Print").click()
        self.page.wait_for_selector(".x-certificate", state="visible")
        self.assertIn("Xflash Buyer Inspection Record", self.page.locator(".x-certificate h2").first.inner_text())

        # Expert Technical Report view on same live session
        self.page.click("#expertLensBtn")
        self.assertIn("Technical Diagnostic Report", self.page.locator(".x-certificate h2").first.inner_text())

    def test_tui_handoff_deeplink_sse_live_sync_and_resume_button(self):
        import json
        from xflash.analysis import analyze_snapshot

        snap = json.loads(SAMPLE_SNAPSHOT_PATH.read_text(encoding="utf-8"))
        snap["inspection"]["id"] = "TUI-SYNC-E2E"
        rep = analyze_snapshot(snap)
        self.db.save_session(snap, rep, operator_notes="Handed off from TUI")

        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}/?session=TUI-SYNC-E2E&lens=expert")
        self.page.wait_for_selector(".x-lens-expert", timeout=5000)
        self.page.wait_for_selector("#sessionResults", state="visible", timeout=5000)
        self.assertIn("TUI-SYNC-E2E", self.page.locator("#verdictBanner").inner_text())
        self.assertTrue(self.page.locator("#copyTuiResumeBtn").is_visible())

        # Verify SSE live sync pushes manual check updates from backend/TUI into active Web UI
        expect(self.page.locator("#appModeBadge")).to_contain_text("SYNC", timeout=5000)
        self.db.record_manual_check("TUI-SYNC-E2E", "keyboard_response", "passed", "Synced from TUI")
        self.page.click("#result-tab-manual")
        expect(self.page.get_by_role("textbox", name="Notes for Keyboard response")).to_have_value(
            "Synced from TUI", timeout=5000
        )

    def test_mobile_viewport_responsiveness(self):
        self.page.set_viewport_size({"width": 375, "height": 812})
        self.page.goto(f"http://{TEST_HOST}:{TEST_PORT}")
        self.page.locator("#snapshotFileInput").set_input_files(str(SAMPLE_SNAPSHOT_PATH))
        self.page.wait_for_selector("#sessionResults", state="visible", timeout=8000)

        overflow = self.page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        self.assertFalse(overflow, "Mobile 375px layout should not horizontally overflow")
        self.assertTrue(self.page.locator(".x-dock").is_visible())
