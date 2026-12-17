"""Distribution, USB bundle, and CI workflow verification tests."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))


class DistributionTests(unittest.TestCase):
    def test_package_staging_excludes_old_builds_and_reports(self):
        from package_release import stage_sources
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for filename in ("src/xflash/__init__.py", "src/xflash/web/static/index.html",
                             "src/xflash/__pycache__/old.pyc", "build/lib/xflash/web/static/old.js",
                             "src/xflash/inspections.sqlite3", "pyproject.toml", "MANIFEST.in", "LICENSE", "README.md"):
                path = root / filename
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("synthetic")
            stage_sources(root, root / "stage")
            staged = {p.name for p in (root / "stage").rglob("*") if p.is_file()}
            self.assertEqual(staged, {"__init__.py", "index.html", "pyproject.toml", "MANIFEST.in", "LICENSE", "README.md"})

    def test_usb_bundle_zip_unpacks_and_runs_offline(self):
        from prepare_offline_usb import bundle_usb_zip

        with tempfile.TemporaryDirectory() as td:
            out_zip = Path(td) / "xflash-usb-portable.zip"
            bundle_usb_zip(out_zip, bin_dir=Path(td))
            self.assertTrue(out_zip.is_file())

            extract_dir = Path(td) / "usb_drive"
            with zipfile.ZipFile(out_zip, "r") as zf:
                zf.extractall(extract_dir)

            for req in ("auto-scan.bat", "auto-scan.sh", "start-xflash.bat", "run-portable.sh", ".portable", "run.py", "src/xflash/tui/app.py"):
                self.assertTrue((extract_dir / req).exists(), f"missing {req} in USB bundle")

            autorun_text = (extract_dir / "autorun.inf").read_text(encoding="utf-8")
            self.assertIn("auto-scan.bat", autorun_text)
            self.assertNotIn("aegis.ico", autorun_text)

            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            proc = subprocess.run(
                [sys.executable, str(extract_dir / "run.py"), "tui", "--once", "help", "--no-color", "--ascii", "--width", "120", "--height", "36"],
                cwd=str(extract_dir),
                env=env,
                capture_output=True,
                text=True,
                timeout=15.0,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("portable (local files)", proc.stdout)
            self.assertIn("Keys", proc.stdout)

    def test_sync_npm_package_matches_pyproject_version(self):
        import json
        from sync_npm_package import read_pyproject_version, sync_npm_package

        info = sync_npm_package(verify=True)
        pkg_json = json.loads((ROOT / "distribution" / "npm" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg_json["version"], read_pyproject_version())
        self.assertEqual(info["version"], pkg_json["version"])
        self.assertGreater(info["files"], 20)

    def test_github_workflows_present_and_well_formed(self):
        wf_dir = ROOT / ".github" / "workflows"
        for name in ("tests.yml", "release-binaries.yml", "publish-npm.yml"):
            path = wf_dir / name
            self.assertTrue(path.is_file(), f"missing workflow {name}")
            text = path.read_text(encoding="utf-8")
            self.assertIn("name:", text)
            self.assertIn("on:", text)
            self.assertIn("jobs:", text)
            try:
                import yaml  # type: ignore
                parsed = yaml.safe_load(text)
                self.assertIsInstance(parsed, dict)
                self.assertIn("jobs", parsed)
            except ImportError:
                pass

    def test_zero_dependency_hygiene_audit(self):
        from check_hygiene import run_hygiene_checks

        self.assertEqual(run_hygiene_checks(), [])


if __name__ == "__main__":
    unittest.main()
