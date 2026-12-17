"""RealBackend: connects the TUI to Xflash's own collector, analysis, report and database code.

Imports are lazy so this module always loads; if a piece is missing the user sees a message in
the status bar instead of a traceback. Tests patch the four `_*` wrappers below.

Known limit: collectors are single-shot (`collect_snapshot`), so the live scan shows two real
steps (collect, analyze) instead of one row per rule. Per-check streaming needs a progress
callback in the collector; when it exists, emit more CheckUpdate events from scan().
"""
from __future__ import annotations

import contextlib
import io
import json
import platform
import socket
import threading
import time
import webbrowser
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

from .adapter import to_session
from .backend import Backend, CheckUpdate, NotSupported, ScanFinished, ScanOptions, ScanStarted
from .model import Session, SessionRef, Status

# ───────────────────────── thin wrappers around the project's functions (patched in tests)


def _collect(claims: dict) -> dict:
    from ..cli import _collect_live_or_fallback        # same fallback behaviour as `xflash scan`
    return _collect_live_or_fallback(claims)


def _analyze(snapshot: dict) -> dict:
    from ..analysis import analyze_snapshot
    return analyze_snapshot(snapshot)


def _render_report(report: dict, fmt: str) -> str:
    from ..report import to_html, to_json
    return to_html(report) if fmt == "html" else to_json(report)


def _save_db(snapshot: dict, report: dict, portable: bool) -> str:
    from ..db import Database, get_default_db_path
    path = get_default_db_path(portable=portable)
    Database(path).save_session(snapshot, report, operator_notes="TUI Inspection")
    return str(path)


def _run_server(host: str, port: int, portable: bool) -> None:
    from ..web.server import run_server
    run_server(host=host, port=port, portable=portable, open_browser=False)


# ───────────────────────── claims coming from the palette (--claim-ram 16 ...) -> snapshot claims
_CLAIM_KEYS = {"model": ("model", str), "cpu": ("cpu", str), "ram": ("ram_gib", float),
               "storage": ("storage_capacity_gb", float), "price": ("price", float), "url": ("listing_url", str)}


def claims_from_options(raw: dict) -> dict:
    out = {}
    for key, value in (raw or {}).items():
        if key not in _CLAIM_KEYS:
            raise ValueError(f"unknown claim '--claim-{key}'. Known: " + ", ".join(sorted(_CLAIM_KEYS)))
        name, cast = _CLAIM_KEYS[key]
        try:
            out[name] = cast(value)
        except ValueError:
            raise ValueError(f"--claim-{key} expects a number, got '{value}'") from None
    return out


def _summarize_snapshot(snapshot: dict) -> str:
    if not isinstance(snapshot, dict):
        return "hardware snapshot collected"
    parts = []
    sys_info = snapshot.get("system") or {}
    model = f"{sys_info.get('vendor', '')} {sys_info.get('model', '')}".strip()
    if model:
        parts.append(model)
    mem = snapshot.get("memory") or {}
    gib = mem.get("total_gib") or ((mem.get("total_bytes") or 0) / 1024 ** 3)
    if gib:
        parts.append(f"{gib:.1f} GiB RAM")
    disks = (snapshot.get("storage") or {}).get("devices") or []
    if disks and isinstance(disks[0], dict) and disks[0].get("capacity_bytes"):
        parts.append(f"{disks[0]['capacity_bytes'] / 1e9:.0f} GB disk")
    bat = snapshot.get("battery") or {}
    if bat.get("design_capacity_mwh") and bat.get("full_charge_capacity_mwh"):
        pct = min(100.0, bat["full_charge_capacity_mwh"] / bat["design_capacity_mwh"] * 100.0)
        parts.append(f"{pct:.0f}% bat")
    return " · ".join(parts) if parts else "hardware snapshot collected"


class RealBackend(Backend):
    name = "xflash"

    def __init__(self, portable: bool = False):
        self.portable = portable
        self._server: Optional[threading.Thread] = None

    # -- static facts for the home screen (cheap, no hardware probing) -----------------------
    def machine(self) -> dict:
        from .. import __version__
        return {"System": f"{platform.system()} {platform.release()}", "Machine": platform.machine(),
                "Version": __version__,
                "Mode": "portable (local files)" if self.portable else "installed",
                "Network": "none used (offline)"}

    def history(self) -> list:
        try:
            from ..db import Database, get_default_db_path
            path = get_default_db_path(portable=self.portable)
            if not path.is_file():
                return []
            db = Database(path)
            refs = []
            for row in db.list_sessions(limit=6):
                sess = db.get_session(row["id"]) or {}
                findings = sess.get("findings") or []
                fail = sum(1 for f in findings if str(f.get("severity", "")).lower() in ("critical", "high", "high_risk", "error"))
                warn = sum(1 for f in findings if str(f.get("severity", "")).lower() in ("warning", "warn", "medium"))
                date = str(row.get("created_at") or "")[:10]
                refs.append(SessionRef(row["id"], date, fail, warn))
            return refs
        except Exception:  # noqa: BLE001 - history is optional on startup
            return []

    # -- live scan, on a worker thread -------------------------------------------------------
    def scan(self, opts: ScanOptions, emit: Callable, cancel: threading.Event) -> None:
        claims = claims_from_options(opts.claims)
        emit(ScanStarted(["collect hardware", "analyze rules"]))
        t0 = time.monotonic()
        emit(CheckUpdate(0, Status.RUNNING))
        notes = io.StringIO()
        with contextlib.redirect_stderr(notes):           # the collector prints notices to stderr
            snapshot = _collect(claims)
        note = notes.getvalue().strip().splitlines()[-1] if notes.getvalue().strip() else ""
        if cancel.is_set():
            return
        emit(CheckUpdate(0, Status.WARN if note else Status.PASS, time.monotonic() - t0,
                         note or _summarize_snapshot(snapshot)))
        t1 = time.monotonic()
        emit(CheckUpdate(1, Status.RUNNING))
        report = _analyze(snapshot)
        if cancel.is_set():
            return
        n = report.get("finding_count", len(report.get("findings") or [])) if isinstance(report, dict) else 0
        emit(CheckUpdate(1, Status.PASS, time.monotonic() - t1, f"{n} finding{'s' if n != 1 else ''}"))
        session = to_session(snapshot, report)
        server_alive = bool(self._server and self._server.is_alive())
        if self.portable or server_alive:                 # persist in portable mode or when live dashboard is active
            try:
                _save_db(snapshot, report, self.portable)
            except Exception:  # noqa: BLE001 - persistence is best effort, as in the CLI
                pass
        emit(ScanFinished(session))

    # -- :open / --session -----------------------------------------------------------------
    def load(self, ref: str) -> Session:
        path = Path(ref)
        if not path.is_file():
            try:
                from ..db import Database, get_default_db_path
                db_path = get_default_db_path(portable=self.portable)
                if db_path.is_file():
                    stored = Database(db_path).get_session(ref)
                    if stored and isinstance(stored.get("snapshot"), dict):
                        rep = stored.get("report")
                        return to_session(stored["snapshot"], rep if isinstance(rep, dict) else _analyze(stored["snapshot"]))
            except Exception:  # noqa: BLE001
                pass
        try:
            snapshot = json.loads(path.read_text(encoding="utf-8"))
        except OSError as e:
            raise NotSupported(f"cannot read {ref}: {e.strerror or e}") from None
        except json.JSONDecodeError as e:
            raise NotSupported(f"{ref} is not valid JSON: {e.msg}") from None
        if not isinstance(snapshot, dict):
            raise NotSupported("top-level JSON value must be an object")
        return to_session(snapshot, _analyze(snapshot))

    # -- :export / :save / :serve ------------------------------------------------------------
    def export(self, session: Session, fmt: str, path: Optional[str]) -> str:
        if not (isinstance(session.raw, tuple) and len(session.raw) == 2):
            raise NotSupported("this session has no report to export")
        from ..db import get_reports_dir
        from ..presentation import sanitize_session_id
        safe_id = sanitize_session_id(session.id, fallback="session")
        base_dir = (get_reports_dir(portable=True) if self.portable else Path("xflash_reports")).resolve()
        if path:
            candidate = Path(path)
            if self.portable:
                out = (base_dir / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()
                if not out.is_relative_to(base_dir):
                    raise NotSupported("portable export path must stay inside xflash_reports/")
            else:
                out = candidate
        else:
            out = base_dir / f"{safe_id}.{fmt}"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(_render_report(session.raw[1], fmt), encoding="utf-8")
        return str(out)

    def save(self, session: Session) -> str:
        if not (isinstance(session.raw, tuple) and len(session.raw) == 2):
            raise NotSupported("this session has no report to save")
        return _save_db(session.raw[0], session.raw[1], self.portable)

    def serve(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        session: Optional[Session] = None,
        lens: Optional[str] = None,
        open_browser: bool = False,
    ) -> str:
        # Persist active TUI session before handoff so the web UI opens directly into it.
        if session is not None and isinstance(session.raw, tuple) and len(session.raw) == 2:
            try:
                _save_db(session.raw[0], session.raw[1], self.portable)
            except Exception:  # noqa: BLE001
                pass

        base_url = f"http://{host}:{port}"
        if not (self._server and self._server.is_alive()):
            with socket.socket() as s:                     # fail fast with a clear message if the port is taken
                if s.connect_ex((host, port)) == 0:
                    raise OSError(f"port {port} is already in use")
            self._server = threading.Thread(
                target=_run_server,
                args=(host, port, self.portable),
                daemon=True,
                name="xflash-dashboard",
            )
            self._server.start()

        params = []
        if session is not None and session.id:
            params.append(f"session={quote(session.id)}")
        if lens in ("expert", "pixel", "buyer"):
            mapped_lens = "buyer" if lens == "pixel" else lens
            params.append(f"lens={mapped_lens}")

        url = f"{base_url}/?{'&'.join(params)}" if params else base_url
        if open_browser:
            threading.Thread(target=lambda: (time.sleep(0.35), webbrowser.open(url)), daemon=True).start()
        return url
