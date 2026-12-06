# @pixelapprentice/xflash

**Xflash — Check before you pay.**  
Offline-first, read-only laptop hardware diagnostics, interactive TUI, and seller listing discrepancy verification.

## Quickstart

Run instantly with `npx`:

```bash
# Launch the interactive Terminal UI (pixel lens on Unicode terminals)
npx @pixelapprentice/xflash tui

# Run a fast live hardware scan in the terminal
npx @pixelapprentice/xflash scan

# Reconcile observed hardware against a seller's listing claims
npx @pixelapprentice/xflash scan --claim-ram 16 --claim-storage 512 --claim-model "ThinkPad T14"
```

Or install globally:

```bash
npm install -g @pixelapprentice/xflash
xflash tui
xflash scan
```

## Offline-First Guarantee

- **Zero runtime dependencies:** Bundles the pure-Python `xflash` package inside `python/`.
- **Zero telemetry / zero network calls:** Diagnostics run 100% locally with no external requests.
- **Read-only by default:** Never writes to the target laptop's internal storage unless explicitly exporting a report.

## Requirements

- **Node.js 16+** (for `npx` / `npm` wrapper)
- **Python 3.10+** on the host machine (auto-discovered across Windows 10/11 and Linux distributions including side-by-side `python3.10`–`python3.14` installs).  
  If Python is unavailable on a target laptop, download the standalone single-file binaries from [GitHub Releases](https://github.com/PixelApprentice/xflash/releases).

## License

MIT — see [LICENSE](LICENSE).
