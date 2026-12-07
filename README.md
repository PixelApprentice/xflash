# Xflash — Check Before You Pay

<p align="center">
  <strong>Offline-first hardware diagnostics, listing discrepancy detector, and used-laptop buyer assurance suite.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="License: MIT"></a>
  <a href="https://python.org"><img src="https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-blue?style=flat-square" alt="Python"></a>
  <a href="#-supported-operating-systems-windows-10--11--major-linux-distros"><img src="https://img.shields.io/badge/platforms-Windows%2010%2F11%20%7C%20Linux-2b7a78?style=flat-square" alt="Platforms"></a>
  <a href="#-zero-trust-offline-security--privacy"><img src="https://img.shields.io/badge/network-0%25%20(100%25%20offline)-orange?style=flat-square" alt="100% Offline"></a>
</p>

---

## 💡 Why Xflash?

Buying a used, refurbished, or marketplace laptop carries real financial risk. Sellers routinely quote original factory listings while hiding worn batteries, high NVMe wear or media errors, unadvertised RAM/SSD downgrades, failing cooling, dead pixels, or wiped OS installs masking aged drives.

Existing hardware utilities rarely solve this cleanly:
1. **Cloud & Tracking Traps:** Many diagnostic suites phone home, require internet, or upload hardware identifiers from a machine you have not bought yet.
2. **Misleading Single "Health Scores":** One composite percentage hides critical media errors, thermal throttling, or capacity mismatches.
3. **Walls of Raw Telemetry:** Tools like HWiNFO or raw `smartctl` output give buyers dozens of registers without telling them *what failed*, *why it matters*, or *what to do next*.
4. **Unsafe Tests:** Destructive disk benchmarks or stress tests should never run automatically on a seller's laptop.

**Xflash** is a strictly **read-only, zero-telemetry, offline-first diagnostic platform** for **Windows 10/11** and **Linux**. It runs cleanly from a **Terminal UI (`xflash tui`)**, a **local Desktop/Web Dashboard (`xflash serve`)**, an **interactive Portable USB drive**, or a **one-click USB Auto-Scan launcher** — giving buyers clear plain-English direction and giving technicians full raw telemetry.

---

## 📸 Screenshots

> All screenshots below are captured offline using the privacy-redacted synthetic inspection fixture ([examples/sample_session.json](examples/sample_session.json)). No real device serials, hostnames, or user data are shown.

### Interactive Web & Desktop Dashboard

<table>
  <tr>
    <td width="50%">
      <strong>Buyer Lens — Verdict, 3-Part Findings &amp; Negotiation Slip</strong><br>
      <img src="docs/screenshots/web-buyer-review.png" alt="Xflash Web Dashboard Buyer Lens">
    </td>
    <td width="50%">
      <strong>Expert Lens — Telemetry Workbench &amp; TUI Handoff</strong><br>
      <img src="docs/screenshots/web-expert-workbench.png" alt="Xflash Web Dashboard Expert Lens">
    </td>
  </tr>
  <tr>
    <td colspan="2">
      <strong>Interactive Hardware Testing Station — Screen Studio (Pixels, 16-Step Grayscale, 1px Sharpness &amp; Motion Hz)</strong><br>
      <img src="docs/screenshots/web-screen-studio.png" alt="Xflash Screen Studio Hardware Test">
    </td>
  </tr>
</table>

### Dependency-Free Terminal UI (`xflash tui`)

<table>
  <tr>
    <td width="50%">
      <strong>Home Overview (Pixel Lens · 130x36)</strong><br>
      <img src="docs/screenshots/tui-home-pixel.png" alt="Xflash TUI Home Screen in Pixel Lens">
    </td>
    <td width="50%">
      <strong>Findings &amp; 3-Part Evidence Card (<code>r</code>)</strong><br>
      <img src="docs/screenshots/tui-rules-pixel.png" alt="Xflash TUI Findings and 3-Part Evidence View">
    </td>
  </tr>
  <tr>
    <td width="50%">
      <strong>Battery Detail Bay (<code>1 BAT</code>)</strong><br>
      <img src="docs/screenshots/tui-battery-pixel.png" alt="Xflash TUI Battery Detail View">
    </td>
    <td width="50%">
      <strong>Responsive Compact Mode (Expert Lens · 80x24)</strong><br>
      <img src="docs/screenshots/tui-compact-expert.png" alt="Xflash TUI Compact Responsive Expert View">
    </td>
  </tr>
</table>

---

## 🚀 Four Ways to Inspect Any Laptop

Choose the workflow that fits your inspection environment:

### 1. Terminal UI (`xflash tui`) + Live TUI ↔ Web Handoff
Inspect any laptop inside Windows Terminal, PowerShell, `conhost`, SSH, `tmux`, or a bare Linux TTY with zero third-party Python dependencies:

```bash
# Interactive TUI (press Enter or :scan to start):
xflash tui

# Immediately begin a live scan on TUI startup:
xflash tui --auto

# Reconcile seller claims right from TUI startup:
xflash tui --auto --claim-ram 16 --claim-storage 512 --claim-price 450
```

Inside `xflash tui`, press **`:`** to open the command palette:
- **`:serve [open]`** persists the active session to SQLite and launches the local Web GUI deep-linked to `?session=<id>&lens=<buyer|expert>` with live SSE synchronization (`SYNC` badge) — manual checks updated in TUI or Web sync live.
- In Expert Web view, click **Resume in TUI** to copy `xflash tui --session <id>` (with `--portable` in USB mode).

### 2. Downloaded Desktop App & Local Web Dashboard (`xflash desktop` / `xflash serve`)
No Python or Node.js required on the laptop you are testing. Download standalone single-file binaries from [**GitHub Releases**](https://github.com/PixelApprentice/xflash/releases) (with `SHA256SUMS.txt`):
- **Windows 10 / 11 Desktop GUI (zero console flash):** `xflash-windows-desktop-x86_64.exe` (or `xflash-windows-x86_64.exe desktop`)
- **Linux (`x86_64`):** `chmod +x xflash-linux-x86_64 && ./xflash-linux-x86_64`

Launching without arguments (or running `xflash desktop`) starts the local server on `127.0.0.1` and opens Xflash in a clean standalone **Desktop App window** (via Microsoft Edge `--app` on Windows 10/11 or Chromium/Chrome/Brave `--app` on Linux with an isolated temporary profile, falling back to your default browser when unavailable). Closing the Desktop App window shuts down the local backend cleanly with zero background leftover processes.

```bash
# Launch standalone Desktop App window:
xflash desktop

# Auto-scan immediately and open directly on the inspection verdict:
xflash desktop --auto --lens buyer

# Install OS Application Menu / Desktop Shortcut (Linux .desktop + SVG icon, Windows .lnk):
xflash desktop --install
```

Need ultra-minimal legacy browser rendering? Run `xflash serve` and open **`http://127.0.0.1:8080/lite`**.

### 3. Zero-Trace Portable USB Mode (`start-xflash.bat` / `run-portable.sh`)
Unpack `xflash-usb-portable.zip` onto any USB stick so nothing touches the target laptop's internal SSD:

```
USB_DRIVE/
├── .portable                # Automatically locks SQLite DB & exports onto the USB drive
├── auto-scan.bat            # Windows 10/11 one-click pre-installed USB Auto-Scan
├── auto-scan.sh             # Linux one-click pre-installed USB Auto-Scan
├── start-xflash.bat         # Windows USB launcher (Desktop Web UI / --lite / tui / --auto)
├── run-portable.sh          # Linux USB launcher (Desktop Web UI / --lite / tui / --auto)
├── autorun.inf              # Windows Explorer Drive Label & AutoRun menu entries
├── src/xflash/              # Pure-stdlib Python engine + prebuilt static Web UI
├── xflash_data/             # Zero-trace USB SQLite database (inspections.sqlite3)
└── xflash_reports/          # Auto-saved Buyer & Technical HTML + JSON reports
```

- **Windows 10 / 11:** Double-click `start-xflash.bat` (auto-detects `xflash.exe`, `xflash-windows-x86_64.exe`, embedded `.\python\python.exe`, or system Python).
- **Linux:** Run `./run-portable.sh` (or `./run-portable.sh tui --portable`).

### 4. Pre-Installed USB Auto-Scan (`auto-scan.bat` / `auto-scan.sh` / `xflash auto`)
For maximum speed at a seller meetup, plug in a prepared USB stick and run **`auto-scan.bat`** (Windows 10/11) or **`./auto-scan.sh`** (Linux) — or run `xflash auto --portable`:

1. **Automatically inspects every read-only subsystem** (`battery`, `storage` SMART/NVMe, `memory`, `cpu`, `thermals`, `fans`, `display`/EDID, `ac_adapter`, `ports`, `network`, OS install age & firmware).
2. **Saves the complete session** to `xflash_data/inspections.sqlite3` on the USB stick.
3. **Exports standalone HTML & JSON certificates** into `xflash_reports/auto-<session>.html` and `.json`.
4. **Prints an actionable `BUYER DIRECTION` box** (`PASSED`, `REVIEW DISCREPANCIES`, `CRITICAL HARDWARE FAULT`, plus suggested price discount & exact commands to resume in TUI or Web UI with `--open-web`).

---

## 🎯 Dual-Lens Architecture: Buyer vs. Expert

| Capability | **Buyer Lens** (`Check before you pay`) | **Expert Lens** (`Inspection console`) |
| :--- | :--- | :--- |
| **Primary Goal** | Plain-English purchase verdict, step progress (`1 -> 2 -> 3`), and negotiation leverage | Deep hardware register audit, rule coverage matrix, and full raw evidence |
| **Listing Input** | Built-in offline listing text extractor (`Extract specs offline`) + simple claims drawer | Structured seller claims inputs (`--claim-ram`, `--claim-storage`, `--claim-cpu`, `--claim-price`) |
| **Gauges & Metrics** | 2 essential gauges (Battery Capacity & NVMe Endurance Used) + verified specs list | 3 gauges (Battery, NVMe Wear, CPU Thermal Sensor) + AC/fan/OS telemetry |
| **Finding Cards** | 3-part Buyer cards (*What's wrong · Why it matters · Recommended action*) | Rule code (`BATTERY_CAPACITY_DEGRADATION`), confidence level, telemetry source, raw evidence |
| **Inspection Workbench** | Offline **Negotiation & Fair-Price Slip** + Copy Seller Script + Physical Checklists | Filterable **Telemetry Workbench**, NVMe `critical_warning` bitmask decode, JSON export, **Resume in TUI** |
| **Printable Summary** | **Buyer Inspection Certificate** (`@media print` one-pager) | **Technical Diagnostic Report** with coverage breakdown |
| **Navigation & TUI** | Buyer-focused studios & checks | Full `Hardware` dock route (`Ctrl+K`) + compact `Expert` TUI lens |

---

## 🛠 Hardware & Interactive Testing Stations

| Subsystem | Automated & Interactive Capabilities |
| :--- | :--- |
| **Battery & Power** | Design vs. full-charge capacity (mWh / uAh), cycle count, AC adapter wattage/online state (`Win32_Battery` + ACPI `BatteryStaticData`/`BatteryFullChargedCapacity` on Windows 10/11; `power_supply` sysfs / `upower` on Linux). |
| **Storage & NVMe** | Multi-drive enumeration, NVMe percentage used, `critical_warning` bitmask decode, unrecoverable `media_errors`, power-on hours (`MSFT_StorageReliabilityCounter` / `Win32_DiskDrive` on Windows; `smartctl`, `nvme log`/`nvme smart-log`, sysfs `hwmon` on Linux). |
| **Memory & CPU** | Observed GiB vs. decimal-GB storage reconciliation, physical core & logical thread counts, architecture (`x86_64`/`ARM64`). |
| **Display Panel & EDID** | Binary EDID parsing (Samsung/LG/BOE/Sharp panel codes, OLED/LCD detection, 10-bit depth, diagonal size), dead-pixel fullscreen cycler, 16-step grayscale, 1px sharpness grid, and compositor refresh rate estimator. |
| **Keyboard, Trackpad & Audio** | Live key press & <35ms switch chatter bounce detector, 9-zone trackpad matrix + pressure gauge, local offline mic/webcam preview and L/R speaker test tones. |
| **Cooling, Ports & OS** | ACPI `platform_profile` inspection/control (where supported by Linux firmware), `hwmon` fan RPM, read-only 5s CPU thermal pulse benchmark, USB speed negotiation, external video connectors, UEFI vs. BIOS/MBR, partition table, and clean-wipe age checks. |

---

## 🖥 Supported Operating Systems (Windows 10 / 11 & Major Linux Distros)

| OS / Environment | Support Details |
| :--- | :--- |
| **Windows 10** (`1809`–`22H2`) | Native PowerShell CIM (`Get-CimInstance`, no deprecated `wmic`), automatic `root/wmi` `BatteryStaticData`/`BatteryFullChargedCapacity` fallback when `Win32_Battery` omits capacities, Windows Terminal + `conhost` VT/ASCII fallback. |
| **Windows 11** (`21H2`–`24H2+`) | Full CIM compliance (`wmic`-free for 24H2+), GPT/MBR boot disk check, `InstallDate` DMTF/ISO/`/Date()/` parsing, Win11 Terminal truecolor + `auto-scan.bat`. |
| **Ubuntu / Debian / Pop!_OS / Mint** | `sysfs`/`procfs`, `dpkg.log` / `installer/syslog` install age, `smartctl` + `nvme-cli` v1/v2 support, truecolor/256-color PTY + `TERM=linux` fallback. |
| **Fedora / RHEL / Rocky / Alma** | Covers both `dnf.log` and Fedora 41+ `dnf5.log` / `anaconda.log`, ACPI `platform_profile`, full DRM/EDID & `hwmon` sensors. |
| **Arch Linux / Manjaro / EndeavourOS** | Parses `/var/log/pacman.log` timestamps cleanly, full `nvme` / `hwmon` / DRM collector support. |
| **openSUSE / Alpine / Minimal Linux** | Handles `zypp/history`, `apk.log`, `/etc/machine-id` fallback, and graceful degradation when `lsblk -J`, `upower`, or root SMART access is absent. |

*Note: macOS is intentionally excluded because no native Apple IOKit collector is implemented.*

---

## 🔒 Zero-Trust Offline Security & Privacy

| Guarantee | Implementation |
| :--- | :--- |
| **100% Loopback Offline** | HTTP server binds strictly to `127.0.0.1`. React SPA (`frontend/`), Tailwind CSS, SVG assets, and `lite.html` are prebuilt into [src/xflash/web/static/](src/xflash/web/static/) with zero external font/CDN requests. |
| **CSRF & DNS-Rebinding Guards** | Rejects non-loopback `Origin`, `Host`, and `Sec-Fetch-Site: cross-site` requests (`403`), enforces 5 MiB JSON payload limits (`413`), and serves strict `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cross-Origin-Resource-Policy: same-origin` headers. |
| **Path & Header Safety** | Sanitizes session IDs (`sanitize_session_id`), prevents `..` path traversal on static files and exports, and eliminates raw `innerHTML` sinks in `lite.html`. |
| **Privacy Redaction** | Recursively strips serial numbers, UUIDs, hostnames, usernames, WWNs, and MAC addresses via [src/xflash/presentation.py](src/xflash/presentation.py) before saving/exporting shareable reports. |
| **Zero Host Mutation** | Strictly read-only hardware telemetry collection; no disk writes to the target drive, no stress/destructive storage tests, and automatic missing-data marking (`inconclusive` / `skipped`, never silent `pass`). |

---

## 📦 Installation & Developer Workflow

### Package / Quickstart Options

```bash
# 1. Instant npm / npx CLI wrapper (requires Node 16+ & Python 3.10+)
npx @pixelapprentice/xflash tui --auto
npx @pixelapprentice/xflash scan --claim-ram 16 --claim-storage 512

# 2. Python ephemeral or source install (zero external runtime Python deps)
pipx run xflash tui
git clone https://github.com/PixelApprentice/xflash.git && cd xflash
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

### Rebuilding Frontend Assets & USB Bundles

```bash
# Rebuild the React 19 + Vite frontend into src/xflash/web/static/
cd frontend && npm install && npm test && npm run build && cd ..

# Stage npm package payload & build portable USB zip bundle
python3 tools/sync_npm_package.py
python3 tools/prepare_offline_usb.py --bundle-zip --out dist/xflash-usb-portable.zip
```

---

## 🧪 Automated Verification

```bash
# 1. Stdlib-only AST & repo hygiene check (37 Python files)
python3 tools/check_hygiene.py

# 2. Frontend unit tests & TypeScript typecheck (Vitest + tsc)
cd frontend && npm test && npx tsc --noEmit && cd ..

# 3. Python unit, collector, TUI, SQLite concurrency, security & Playwright E2E suite
.venv/bin/python -m unittest discover -s tests -v

# 4. Node.js npm wrapper tests & tarball budget check
cd distribution/npm && npm test && npm pack --dry-run
```

See [docs/known-limitations.md](docs/known-limitations.md) for verified host hardware vs. mocked/CI test boundaries.

---

## 👨‍💻 Maintainer & Contributing

Created by **[PixelApprentice](https://github.com/PixelApprentice)** · Repository: [github.com/PixelApprentice/xflash](https://github.com/PixelApprentice/xflash)

Issues, real hardware collector fixtures, and pull requests are welcome. Please keep runtime Python dependencies stdlib-only and include synthetic fixtures covering missing/permission-denied telemetry for any new collector changes.

---

## 📄 License

Licensed under the [MIT License](LICENSE).
