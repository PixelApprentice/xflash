"""Command-line entry point for Xflash Laptop Diagnostics."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .analysis import analyze_snapshot
from .cli_ui import format_terminal_report
from .report import to_html, to_json
from .web.server import run_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xflash",
        description="Xflash: Check before you pay. Offline-first laptop hardware diagnostics, discrepancy detection, and buyer assurance.",
    )
    parser.add_argument("--version", "-V", action="version", version=f"xflash {__version__}")
    subparsers = parser.add_subparsers(dest="subcommand", help="Sub-commands")

    # 1. Scan / Inspect Command (Live Terminal Diagnostics)
    scan_parser = subparsers.add_parser("scan", aliases=["inspect", "check"], help="Run live hardware inspection directly in the terminal")
    scan_parser.add_argument("snapshot", nargs="?", type=Path, help="Optional snapshot JSON file (default: live probe of current laptop hardware)")
    scan_parser.add_argument("--claim-model", help="Seller's advertised laptop model (e.g. 'ThinkPad T14 Gen 2')")
    scan_parser.add_argument("--claim-ram", type=float, help="Seller's advertised RAM in GiB (e.g. 16)")
    scan_parser.add_argument("--claim-storage", type=float, help="Seller's advertised storage in GB (e.g. 512)")
    scan_parser.add_argument("--claim-cpu", help="Seller's advertised CPU spec (e.g. 'Intel Core i7')")
    scan_parser.add_argument("--claim-price", type=float, help="Listing asking price in local currency")
    scan_parser.add_argument("--url", help="Marketplace listing URL or memo (stored locally, zero network lookup)")
    scan_parser.add_argument("--format", choices=("terminal", "json", "html"), default="terminal", help="Output display format (default: terminal)")
    scan_parser.add_argument("--output", "-o", type=Path, help="Write report to specified output file")
    scan_parser.add_argument("--export-html", type=Path, help="Additionally export an offline HTML report to file")
    scan_parser.add_argument("--export-json", type=Path, help="Additionally export an offline JSON report to file")
    scan_parser.add_argument("--save-db", action="store_true", help="Save inspection session into local SQLite database")
    scan_parser.add_argument("--no-color", action="store_true", help="Disable ANSI color output in terminal")
    scan_parser.add_argument("--portable", action="store_true", default=argparse.SUPPRESS, help="Run in portable USB mode")

    # 1b. Comprehensive Auto-Scan Command (Pre-Installed USB / Hands-Free Inspection)
    auto_parser = subparsers.add_parser(
        "auto",
        aliases=["auto-scan"],
        help="Automatically inspect nearly every hardware aspect, export USB reports, save session, and print buyer direction",
    )
    auto_parser.add_argument("--claim-model", help="Seller's advertised laptop model")
    auto_parser.add_argument("--claim-ram", type=float, help="Seller's advertised RAM in GiB")
    auto_parser.add_argument("--claim-storage", type=float, help="Seller's advertised storage in GB")
    auto_parser.add_argument("--claim-cpu", help="Seller's advertised CPU spec")
    auto_parser.add_argument("--claim-price", type=float, help="Listing asking price in local currency")
    auto_parser.add_argument("--url", help="Marketplace listing URL or memo (stored locally)")
    auto_parser.add_argument("--export-dir", type=Path, help="Directory for HTML/JSON reports (default: xflash_reports)")
    auto_parser.add_argument("--no-color", action="store_true", help="Disable ANSI color output in terminal")
    auto_parser.add_argument("--portable", action="store_true", default=argparse.SUPPRESS, help="Run in portable USB mode")
    auto_parser.add_argument("--open-web", action="store_true", help="Also open the interactive local web dashboard on the scanned session")
    auto_parser.add_argument("--lens", choices=("buyer", "expert"), default="buyer", help="Initial Web UI lens when --open-web is used")
    auto_parser.add_argument("--port", type=int, default=8080, help="Web UI port when --open-web is used (default: 8080)")

    # 2. Serve Command (Local Offline Web Dashboard)
    serve_parser = subparsers.add_parser("serve", help="Launch local offline web dashboard & REST server")
    serve_parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)")
    serve_parser.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")
    serve_parser.add_argument("--portable", action="store_true", default=argparse.SUPPRESS, help="Run in portable USB mode (stores DB on current drive)")
    serve_parser.add_argument("--no-browser", action="store_true", help="Do not automatically launch web browser on startup")
    serve_parser.add_argument("--allow-remote", action="store_true", help="Explicitly allow non-loopback host binding (unauthenticated; trusted LAN only)")

    # 2b. Desktop Application Window Command (Windows 10/11 Edge/Chrome App & Linux Desktop)
    desktop_parser = subparsers.add_parser(
        "desktop",
        aliases=["app", "gui"],
        help="Launch Xflash in an isolated native Desktop app window (Edge/Chrome --app mode with browser fallback)",
    )
    desktop_parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)")
    desktop_parser.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")
    desktop_parser.add_argument("--portable", action="store_true", default=argparse.SUPPRESS, help="Run in portable USB mode")
    desktop_parser.add_argument("--auto", action="store_true", help="Automatically scan laptop first and open directly on the results")
    desktop_parser.add_argument("--claim-model", help="Seller's advertised laptop model (with --auto)")
    desktop_parser.add_argument("--claim-ram", type=float, help="Seller's advertised RAM in GiB (with --auto)")
    desktop_parser.add_argument("--claim-storage", type=float, help="Seller's advertised storage in GB (with --auto)")
    desktop_parser.add_argument("--claim-cpu", help="Seller's advertised CPU spec (with --auto)")
    desktop_parser.add_argument("--claim-price", type=float, help="Listing asking price (with --auto)")
    desktop_parser.add_argument("--url", help="Marketplace listing URL or memo (with --auto)")
    desktop_parser.add_argument("--lens", choices=("buyer", "expert"), default="buyer", help="Initial Desktop lens (default: buyer)")
    desktop_parser.add_argument("--no-browser", action="store_true", help="Start desktop local service without opening a window")
    desktop_parser.add_argument("--install", action="store_true", help="Install OS Desktop / Application Menu shortcut and exit")
    desktop_parser.add_argument("--allow-remote", action="store_true", help="Explicitly allow non-loopback host binding")

    # 3. Analyze Command (Snapshot File Analysis)
    analyze_parser = subparsers.add_parser("analyze", help="Analyze a pre-recorded snapshot JSON file")
    analyze_parser.add_argument("snapshot", type=Path, help="Input snapshot JSON file")
    analyze_parser.add_argument("--format", choices=("terminal", "json", "html"), default="terminal", help="Report format (default: terminal)")
    analyze_parser.add_argument("--output", "-o", type=Path, help="Output file; defaults to stdout")
    analyze_parser.add_argument("--no-color", action="store_true", help="Disable ANSI color output")
    analyze_parser.add_argument("--save-db", action="store_true", help="Save session to local SQLite database")

    # 4. TUI Command (interactive terminal UI)
    tui_parser = subparsers.add_parser("tui", help="Interactive terminal UI (rich, keyboard-driven)")
    tui_parser.add_argument("snapshot", nargs="?", type=Path, help="Optional snapshot JSON file to inspect in TUI")
    tui_parser.add_argument("--session", metavar="REF", help="Open a saved session instead of scanning")
    tui_parser.add_argument("--plain", action="store_true", help="Plain text report (default when output is piped)")
    tui_parser.add_argument("--once", metavar="SCREEN", nargs="?", const="rules",
                            help="Print one frame and exit (home, rules, scan, palette, help, or a page id)")
    tui_parser.add_argument("--width", type=int, help="Force terminal width in columns")
    tui_parser.add_argument("--height", type=int, help="Force terminal height in rows")
    tui_parser.add_argument("--no-color", action="store_true", help="Disable ANSI colour")
    tui_parser.add_argument("--ascii", action="store_true", help="ASCII-only glyphs for legacy consoles")
    tui_parser.add_argument("--lens", choices=("auto", "expert", "pixel"), default="auto", help="UI lens preference")
    tui_parser.add_argument("--auto", action="store_true", help="Immediately run a live hardware scan on TUI startup")
    tui_parser.add_argument("--portable", action="store_true", default=argparse.SUPPRESS, help="Run in portable USB mode")

    # Global flags
    parser.add_argument("--portable", action="store_true", help="Run in portable USB mode")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically launch web browser on startup")

    return parser


def _collect_live_or_fallback(claims: dict[str, Any]) -> dict[str, Any]:
    """Collect live system snapshot via platform collector, falling back gracefully if unavailable."""
    try:
        from .collectors import get_collector
        collector = get_collector()
        return collector.collect_snapshot(claims=claims)
    except Exception as exc:
        import platform
        print(f"Notice: Live collector encountered: {exc}. Using base platform inventory.", file=sys.stderr)
        return {
            "inspection": {"id": "LIVE-PROBE-001"},
            "system": {
                "vendor": "Unknown",
                "model": platform.machine(),
                "os_name": platform.system(),
                "kernel_release": platform.release(),
            },
            "claims": claims,
        }


def _build_claims_from_args(args: argparse.Namespace) -> dict[str, Any]:
    claims: dict[str, Any] = {}
    if getattr(args, "claim_model", None):
        claims["model"] = args.claim_model
    if getattr(args, "claim_ram", None) is not None:
        claims["ram_gib"] = args.claim_ram
    if getattr(args, "claim_storage", None) is not None:
        claims["storage_capacity_gb"] = args.claim_storage
    if getattr(args, "claim_cpu", None):
        claims["cpu"] = args.claim_cpu
    if getattr(args, "claim_price", None) is not None:
        claims["price"] = args.claim_price
    if getattr(args, "url", None):
        claims["listing_url"] = args.url
    return claims


def _run_scan_command(args: argparse.Namespace) -> int:
    """Execute live or snapshot terminal hardware scan."""
    claims = _build_claims_from_args(args)

    snapshot_path = getattr(args, "snapshot", None)
    if snapshot_path:
        try:
            with snapshot_path.open("r", encoding="utf-8") as handle:
                snapshot = json.load(handle)
            if not isinstance(snapshot, dict):
                raise ValueError("Top-level JSON value must be an object")
            if claims:
                snapshot["claims"] = {**(snapshot.get("claims") or {}), **claims}
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"error: unable to read snapshot file: {exc}", file=sys.stderr)
            return 2
    else:
        snapshot = _collect_live_or_fallback(claims)

    try:
        report = analyze_snapshot(snapshot)
    except Exception as exc:
        print(f"error: hardware analysis failed: {exc}", file=sys.stderr)
        return 2

    # Save to SQLite database if requested
    is_portable = getattr(args, "portable", False)
    if getattr(args, "save_db", False) or is_portable:
        try:
            from .db import Database, get_default_db_path
            db = Database(get_default_db_path(portable=is_portable))
            db.save_session(snapshot, report, operator_notes="CLI Inspection")
        except Exception as exc:
            print(f"Notice: SQLite persistence skipped ({exc})", file=sys.stderr)

    # Handle output exports
    if getattr(args, "export_html", None):
        try:
            html_content = to_html(report)
            args.export_html.parent.mkdir(parents=True, exist_ok=True)
            args.export_html.write_text(html_content, encoding="utf-8")
            print(f"✔ HTML report exported to: {args.export_html}", file=sys.stderr)
        except OSError as exc:
            print(f"error exporting HTML: {exc}", file=sys.stderr)

    if getattr(args, "export_json", None):
        try:
            json_content = to_json(report)
            args.export_json.parent.mkdir(parents=True, exist_ok=True)
            args.export_json.write_text(json_content, encoding="utf-8")
            print(f"✔ JSON report exported to: {args.export_json}", file=sys.stderr)
        except OSError as exc:
            print(f"error exporting JSON: {exc}", file=sys.stderr)

    # Format primary output
    report_format = getattr(args, "format", "terminal")
    use_color = not getattr(args, "no_color", False)

    if report_format == "html":
        output = to_html(report)
    elif report_format == "json":
        output = to_json(report)
    else:
        output = format_terminal_report(snapshot, report, use_color=use_color)

    output_path = getattr(args, "output", None)
    if output_path:
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(output, encoding="utf-8")
            print(f"✔ Report written to: {output_path}")
        except OSError as exc:
            print(f"error writing output: {exc}", file=sys.stderr)
            return 2
    else:
        print(output)

    # Exit code reflects findings: 0 if passed/clean, 1 if high risk/critical anomalies detected
    return 1 if report.get("risk_state") in ("high", "high_risk", "critical") else 0


def _build_auto_direction(snapshot: dict[str, Any], report: dict[str, Any]) -> tuple[str, list[str]]:
    """Compute clear, evidence-bounded buyer direction and next actions for auto-scan."""
    from .listing_parser import suggest_bargaining_discount
    from .presentation import verdict_summary

    battery = snapshot.get("battery") or {}
    bat_health = battery.get("health_pct")
    design, full = battery.get("design_capacity_mwh"), battery.get("full_charge_capacity_mwh")
    if type(design) in (int, float) and type(full) in (int, float) and 0 <= full <= design and design > 0:
        bat_health = 100 * full / design
    bat_wear = 100 - bat_health if type(bat_health) in (int, float) and 0 <= bat_health <= 100 else None
    devices = (snapshot.get("storage") or {}).get("devices") or []
    counters = [d.get("media_errors") for d in devices if isinstance(d, dict)]
    valid = [n for n in counters if type(n) is int and n >= 0]
    media_errors = sum(valid) if valid and (len(valid) == len(devices) or any(valid)) else None
    coverage = report.get("coverage") or {}
    comparisons = {"passed": True, "high": False, "warning": False}
    ram_match = comparisons.get(coverage.get("memory_capacity_claim"))
    storage_match = comparisons.get(coverage.get("storage_capacity_claim"))
    claims = snapshot.get("claims") or {}
    asking = claims.get("asking_price") if claims.get("asking_price") is not None else claims.get("price")

    advice = suggest_bargaining_discount(
        findings=report.get("findings") or [],
        ram_match=ram_match,
        storage_match=storage_match,
        battery_wear_pct=bat_wear,
        thermal_throttling=None,
        media_errors=media_errors,
        asking_price=float(asking) if isinstance(asking, (int, float)) else None,
    )

    _, headline, _ = verdict_summary(report)
    steps: list[str] = [advice["summary"]]
    for pt in advice.get("bargaining_points", [])[:4]:
        steps.append(f"• {pt}")

    ext = snapshot.get("system_extended") or {}
    if ext.get("is_recent_wipe"):
        steps.append(f"• OS install appears recent ({ext.get('os_install_age_estimate', 'recent')}) — check SSD power-on hours for resale wipe context.")
    skipped = [k for k, v in coverage.items() if str(v).lower() in ("skipped", "unavailable", "unknown")]
    if skipped:
        steps.append(f"• {len(skipped)} check(s) could not verify sensors automatically ({', '.join(skipped[:4])}); verify physically.")
    steps.append("• Run physical Screen, Keyboard, Trackpad, Ports, and Chassis checks in Xflash Web UI or TUI before paying.")
    return headline, steps


def _run_auto_command(args: argparse.Namespace) -> int:
    """Hands-free comprehensive auto-scan for portable USB / desktop inspection workflows."""
    from .db import Database, get_default_db_path, get_reports_dir, is_portable_mode
    from .presentation import sanitize_session_id

    claims = _build_claims_from_args(args)
    portable = True if getattr(args, "portable", False) else is_portable_mode()
    snapshot = _collect_live_or_fallback(claims)
    report = analyze_snapshot(snapshot)
    use_color = not getattr(args, "no_color", False)

    session_id = str((snapshot.get("inspection") or {}).get("id") or "AUTO-SCAN")
    db_path = get_default_db_path(portable=portable)
    try:
        db = Database(db_path)
        saved_id = db.save_session(snapshot, report, operator_notes="Auto-Scan Inspection")
        if saved_id:
            session_id = str(saved_id)
    except Exception as exc:
        print(f"Notice: SQLite persistence skipped ({exc})", file=sys.stderr)

    reports_dir = Path(args.export_dir) if getattr(args, "export_dir", None) else get_reports_dir(portable=portable)
    safe_id = sanitize_session_id(session_id, fallback="AUTO-SCAN")
    html_path = reports_dir / f"auto-{safe_id}.html"
    json_path = reports_dir / f"auto-{safe_id}.json"
    try:
        reports_dir.mkdir(parents=True, exist_ok=True)
        html_path.write_text(to_html(report), encoding="utf-8")
        json_path.write_text(to_json(report), encoding="utf-8")
    except OSError as exc:
        print(f"Notice: Could not write auto-scan reports ({exc})", file=sys.stderr)

    print(format_terminal_report(snapshot, report, use_color=use_color))
    headline, steps = _build_auto_direction(snapshot, report)
    print("=" * 72)
    print(f" BUYER DIRECTION: {headline}  (Session: {session_id})")
    print("=" * 72)
    for line in steps:
        print(f" {line}")
    print("-" * 72)
    print(f" Saved HTML Report : {html_path}")
    print(f" Saved JSON Report : {json_path}")
    print(f" Saved SQLite DB   : {db_path}")
    print(f" Explore in TUI    : xflash tui --session {session_id}" + (" --portable" if portable else ""))
    print(" Open Web UI       : xflash serve" + (" --portable" if portable else ""))
    print("=" * 72)

    if getattr(args, "open_web", False):
        lens = getattr(args, "lens", "buyer")
        run_server(
            host="127.0.0.1",
            port=getattr(args, "port", 8080),
            portable=portable,
            open_browser=True,
            initial_query=f"session={session_id}&lens={lens}",
        )

    return 1 if report.get("risk_state") in ("high", "high_risk", "critical") else 0


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        try:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            if hasattr(sys.stderr, "reconfigure"):
                sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    argv = list(sys.argv[1:] if argv is None else argv)

    # Keep the original laptop-inspector <file.json> entry point offline.
    if argv and not argv[0].startswith("-") and argv[0].lower().endswith(".json"):
        argv.insert(0, "analyze")
    if argv[:2] == ["--portable", "--auto"]:
        argv[1] = "auto"

    # `xflash [--portable] tui ...`: the TUI owns its own flags, so give it everything after `tui`.
    for i, token in enumerate(argv):
        if token == "tui":
            from .tui import main as tui_main
            return tui_main(argv[i + 1:] + (["--portable"] if "--portable" in argv[:i] else []))
        if not token.startswith("-"):
            break

    args = build_parser().parse_args(argv)

    is_portable = getattr(args, "portable", False)
    no_browser = getattr(args, "no_browser", False)

    if args.subcommand in ("scan", "inspect", "check"):
        return _run_scan_command(args)

    if args.subcommand in ("auto", "auto-scan"):
        return _run_auto_command(args)

    if args.subcommand == "serve":
        from .web.server import _is_loopback_host
        allow_remote = bool(getattr(args, "allow_remote", False))
        if not allow_remote and not _is_loopback_host(args.host):
            print(
                f"error: refusing non-loopback host '{args.host}' without --allow-remote (Xflash API is unauthenticated).",
                file=sys.stderr,
            )
            return 2
        if allow_remote and not _is_loopback_host(args.host):
            print(
                f"WARNING: binding unauthenticated Xflash dashboard to non-loopback host '{args.host}'.",
                file=sys.stderr,
            )
        run_server(
            host=args.host,
            port=args.port,
            portable=is_portable,
            open_browser=not no_browser,
            allow_remote=allow_remote,
        )
        return 0

    if args.subcommand in ("desktop", "app", "gui"):
        from .desktop import install_desktop_shortcut, run_desktop_app
        from .web.server import _is_loopback_host
        if getattr(args, "install", False):
            dest = install_desktop_shortcut(portable=is_portable)
            if sys.stdout is not None:
                print(f"Installed Xflash Desktop shortcut: {dest}")
            return 0
        allow_remote = bool(getattr(args, "allow_remote", False))
        if not allow_remote and not _is_loopback_host(args.host):
            print(
                f"error: refusing non-loopback host '{args.host}' without --allow-remote.",
                file=sys.stderr,
            )
            return 2
        return run_desktop_app(
            host=args.host,
            port=args.port,
            portable=is_portable,
            auto_scan=getattr(args, "auto", False),
            claims=_build_claims_from_args(args),
            lens=getattr(args, "lens", "buyer"),
            browser_mode=not no_browser,
        )

    if args.subcommand == "analyze":
        return _run_scan_command(args)

    # If no subcommand provided: launch Desktop app window cleanly
    from .desktop import run_desktop_app
    if sys.stdout is not None:
        print("Launching Xflash Desktop Application...")
        print("Tips: 'xflash tui --auto' (terminal UI) | 'xflash auto --portable' (USB auto-scan)")
    return run_desktop_app(
        host="127.0.0.1",
        port=8080,
        portable=is_portable,
        browser_mode=not no_browser,
    )


if __name__ == "__main__":
    raise SystemExit(main())
