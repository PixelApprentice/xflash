# Xflash shop inspection guide

Get permission before inspecting a laptop. Prepare a writable USB drive with Xflash and check the startup command on a matching platform before visiting the shop. The kit runs inside the installed operating system. It does not boot the laptop.

## Prepare the kit

From a source checkout, run `python3 tools/prepare_offline_usb.py --bundle-zip --out dist/xflash-usb-portable.zip`. The tool includes available standalone binaries from the build directory. Extract the archive before use. A source-only kit needs a working Python 3.10+ interpreter with SQLite. The optional Windows embeddable runtime is Windows-specific. Preparing it with `prepare-usb.bat` or `prepare-usb.sh` can download files, so do this separately with network access.

| From the extracted folder | Dashboard | Terminal scan | Save a scan and reports |
|---|---|---|---|
| Windows 10/11 | `.\start-xflash.bat` | `.\start-xflash.bat scan` | `.\auto-scan.bat` |
| Linux or macOS | `sh run-portable.sh` | `sh run-portable.sh scan` | `sh auto-scan.sh` |

If runtime detection fails, set `XFLASH_PYTHON` to an absolute path to a compatible Python executable. On macOS, ARM Linux and minimal distributions, plan for the Python path. On a headless system, use the terminal scan. In browser fallback mode, stop the server with Ctrl+C when finished.

Portable mode directs the session database to `xflash_data/` and automatic reports to `xflash_reports/` on the kit. Check that the files were saved before unplugging. Operating systems and browsers may keep temporary files, history or logs. Review exports for identifying details before sharing.

## Inspect the evidence

1. Record the advertised configuration before scanning. For instance, run `sh run-portable.sh scan --claim-ram 16 --claim-storage 512` on Linux or macOS.
2. Check which readings are available. Windows uses CIM. Linux depends on kernel interfaces and permissions. macOS provides basic model, CPU, RAM and partial power data. Leave unsupported checks open.
3. Review battery wear alongside cycles. Recalibration, replacement and calendar age can explain discrepancies. Inspect the chassis, charger and hinges manually.
4. Review disk capacity separately from device-specific health counters. An OS installation date does not establish when a drive was purchased or why it was reinstalled.
5. Check the screen, keyboard, trackpad, camera, audio and ports with permission. A browser test cannot certify panel specifications.
6. Review incomplete checks with the seller. The optional CPU pulse and Linux thermal profile changes each require separate confirmation. Neither is required for an inspection.
