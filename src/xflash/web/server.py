"""Local HTTP server, SSE sync bus, and hardened REST API for Xflash."""
from __future__ import annotations

import json
import math
import queue
import re
import sys
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .. import __version__
from ..analysis import analyze_snapshot
from ..benchmark import run_cpu_pulse
from ..collectors import get_collector
from ..db import Database, get_default_db_path, get_reports_dir, is_portable_mode
from ..listing_parser import parse_listing_claims, suggest_bargaining_discount
from ..presentation import redact_sensitive, sanitize_session_id
from ..report import to_html, to_json

STATIC_DIR = Path(__file__).parent / "static"
MAX_BODY_BYTES = 5 * 1024 * 1024  # 5 MiB request ceiling
MAX_LISTING_CHARS = 50_000
MAX_SSE_CLIENTS = 32
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
ALLOWED_MANUAL_STATUSES = frozenset({
    "passed",
    "failed",
    "not_tested",
    "not_applicable",
    "inconclusive",
    "skipped",
})
VALID_CHECK_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

SPA_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "media-src 'self' blob:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)
LITE_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)


class _XflashHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class EventBroker:
    """Thread-safe pub/sub broker for Server-Sent Events (TUI <-> Web live sync)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: list[queue.Queue[str]] = []

    def subscribe(self) -> queue.Queue[str] | None:
        q: queue.Queue[str] = queue.Queue(maxsize=64)
        with self._lock:
            if len(self._clients) >= MAX_SSE_CLIENTS:
                return None
            self._clients.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[str]) -> None:
        with self._lock:
            self._clients = [c for c in self._clients if c is not q]

    def publish(self, event_type: str, session_id: str) -> None:
        payload = json.dumps({
            "type": event_type,
            "session_id": session_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        frame = f"event: session_sync\ndata: {payload}\n\n"
        with self._lock:
            clients = list(self._clients)
        for q in clients:
            try:
                q.put_nowait(frame)
            except queue.Full:
                pass


def _is_loopback_origin(origin: str) -> bool:
    if not origin:
        return False
    try:
        parsed = urlparse(origin)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        return False
    if parsed.path not in ("", "/"):
        return False
    host = (parsed.hostname or "").lower()
    return host in LOOPBACK_HOSTS


def _is_loopback_host(host: str) -> bool:
    return (host or "").strip().strip("[]").lower() in LOOPBACK_HOSTS


def _host_header_allowed(host_header: str | None, server_host: str) -> bool:
    if not _is_loopback_host(server_host):
        return True
    if not host_header:
        return True
    raw = host_header.strip().lower()
    if raw.startswith("["):
        hostname = raw.split("]", 1)[0].lstrip("[")
    else:
        hostname = raw.split(":", 1)[0]
    return hostname in LOOPBACK_HOSTS


class InspectorRequestHandler(SimpleHTTPRequestHandler):
    """Custom HTTP handler serving the dashboard SPA and local JSON REST APIs."""

    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8",
        ".html": "text/html; charset=utf-8",
    }

    def __init__(
        self,
        *args: Any,
        db: Database | None = None,
        portable: bool | None = None,
        broker: EventBroker | None = None,
        server_host: str = "127.0.0.1",
        desktop_mode: bool = False,
        **kwargs: Any,
    ) -> None:
        self.portable = portable
        self.db = db if db is not None else Database(get_default_db_path(portable=self.portable))
        self.broker = broker
        self.server_host = server_host
        self.desktop_mode = desktop_mode
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        # Guard against sys.stderr being None inside Windows --noconsole executables.
        if sys.stderr is None:
            return
        super().log_message(format, *args)

    def _validated_cors_origin(self) -> tuple[bool, str | None]:
        origin = self.headers.get("Origin")
        if not origin:
            return True, None
        if _is_loopback_origin(origin):
            return True, origin
        return False, None

    def _validate_request_security(self, *, state_changing: bool = False) -> bool:
        if not _host_header_allowed(self.headers.get("Host"), self.server_host):
            self._send_error_json("Forbidden Host header (DNS rebinding protection)", HTTPStatus.FORBIDDEN)
            return False

        origin_ok, _ = self._validated_cors_origin()
        if not origin_ok:
            self._send_error_json("Cross-origin request from non-loopback origin blocked", HTTPStatus.FORBIDDEN)
            return False

        if state_changing:
            fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
            if fetch_site and fetch_site not in ("same-origin", "same-site", "none"):
                self._send_error_json("Cross-site state-changing request blocked", HTTPStatus.FORBIDDEN)
                return False
        return True

    def _send_security_headers(self, *, csp: str | None = None) -> None:
        self._sec_headers_sent = True
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if csp:
            self.send_header("Content-Security-Policy", csp)

        origin_ok, origin = self._validated_cors_origin()
        if origin_ok and origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _send_json(self, data: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers()
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> None:
        self._send_json({"error": message, "status": status.value}, status=status)

    def _read_body_json(self) -> tuple[dict[str, Any] | None, HTTPStatus | None, str | None]:
        if self.headers.get("Transfer-Encoding"):
            return None, HTTPStatus.BAD_REQUEST, "Transfer-Encoding is not supported"
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError:
            return None, HTTPStatus.BAD_REQUEST, "Invalid Content-Length header"
        if length < 0:
            return None, HTTPStatus.BAD_REQUEST, "Negative Content-Length header"
        if length > MAX_BODY_BYTES:
            return None, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"Payload exceeds {MAX_BODY_BYTES // (1024 * 1024)} MiB limit"
        if length == 0:
            return {}, None, None
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            return None, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Content-Type must be application/json"
        try:
            raw = self.rfile.read(length).decode("utf-8")
            parsed = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, HTTPStatus.BAD_REQUEST, "Invalid JSON payload"
        if not isinstance(parsed, dict):
            return None, HTTPStatus.BAD_REQUEST, "JSON body must be an object"
        return parsed, None, None

    def _serve_html_bytes(self, content: bytes, *, csp: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self._send_security_headers(csp=csp)
        self.end_headers()
        self.wfile.write(content)

    def _save_session_record(self, snapshot: dict[str, Any], report: dict[str, Any], operator_notes: str | None) -> dict[str, Any]:
        full_record = None
        try:
            session_id = self.db.save_session(snapshot, report, operator_notes=operator_notes)
            full_record = self.db.get_session(session_id)
        except Exception:
            pass
        if not full_record:
            fallback_id = sanitize_session_id(
                (snapshot.get("inspection") or {}).get("id"),
                fallback=f"LIVE-{int(datetime.now(timezone.utc).timestamp())}",
            )
            full_record = {
                "id": fallback_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "snapshot": snapshot,
                "report": report,
                "operator_notes": operator_notes,
            }
        return full_record

    def end_headers(self) -> None:
        if not getattr(self, "_sec_headers_sent", False):
            self._send_security_headers()
        self._sec_headers_sent = False
        super().end_headers()

    def do_OPTIONS(self) -> None:
        if not self._validate_request_security():
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_security_headers()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        if not self._validate_request_security():
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path == "/api/health":
            is_portable = is_portable_mode() if self.portable is None else self.portable
            self._send_json({
                "status": "healthy",
                "application": "Xflash Diagnostics",
                "version": __version__,
                "offline_mode": True,
                "portable_mode": is_portable,
                "desktop_mode": bool(self.desktop_mode),
                "db_path": str(self.db.db_path),
                "reports_dir": str(get_reports_dir(portable=is_portable)),
                "live_sync": self.broker is not None,
            })
            return

        if path == "/api/events":
            self._handle_sse_events()
            return

        if path == "/api/probe":
            try:
                specs = get_collector().probe_host_specs()
                self._send_json(specs)
            except Exception:
                self._send_error_json("Hardware probe failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/ports":
            try:
                self._send_json(get_collector().collect_ports())
            except Exception:
                self._send_error_json("Port query failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/network":
            try:
                self._send_json(get_collector().collect_network())
            except Exception:
                self._send_error_json("Network query failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/system/extended":
            try:
                self._send_json(get_collector().collect_system_extended())
            except Exception:
                self._send_error_json("System extended probe failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/fans":
            try:
                self._send_json(get_collector().collect_fans())
            except Exception:
                self._send_error_json("Fan query failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/fan/profiles":
            try:
                self._send_json(get_collector().get_fan_profiles())
            except Exception:
                self._send_error_json("Fan profile query failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/sessions":
            self._send_json({"sessions": self.db.list_sessions(limit=100)})
            return

        if path == "/api/sessions/latest":
            latest = self.db.get_latest_session()
            if not latest:
                self._send_error_json("No saved sessions", HTTPStatus.NOT_FOUND)
                return
            self._send_json(latest)
            return

        if path.startswith("/api/sessions/"):
            session_id = unquote(path[len("/api/sessions/"):])
            session = self.db.get_session(session_id)
            if not session:
                self._send_error_json("Session not found", HTTPStatus.NOT_FOUND)
                return
            self._send_json(session)
            return

        if path.startswith("/api/export/"):
            parts = path.strip("/").split("/")
            if len(parts) == 4 and parts[3] in ("html", "json"):
                session_id = unquote(parts[2])
                export_format = parts[3]
                session = self.db.get_session(session_id)
                if not session:
                    self._send_error_json("Session not found", HTTPStatus.NOT_FOUND)
                    return
                report = redact_sensitive(session["report"])
                if export_format == "html":
                    content = to_html(report).encode("utf-8")
                    mime = "text/html; charset=utf-8"
                else:
                    content = to_json(report).encode("utf-8")
                    mime = "application/json; charset=utf-8"

                safe_name = sanitize_session_id(session_id, fallback="session")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Content-Disposition", f'attachment; filename="report-{safe_name}.{export_format}"')
                self._send_security_headers()
                self.end_headers()
                self.wfile.write(content)
                return

        if path in ("/lite", "/lite.html"):
            lite_file = STATIC_DIR / "lite.html"
            if lite_file.is_file():
                self._serve_html_bytes(lite_file.read_bytes(), csp=LITE_CSP)
                return

        # Serve static assets safely or fallback to index.html for SPA routes
        rel_path = parsed.path.lstrip("/")
        static_root = STATIC_DIR.resolve()
        file_path = (STATIC_DIR / rel_path).resolve()
        if rel_path and file_path.is_relative_to(static_root) and file_path.is_file():
            if file_path.name == "index.html":
                self._serve_html_bytes(file_path.read_bytes(), csp=SPA_CSP)
            else:
                super().do_GET()
        elif rel_path.startswith("assets/") or Path(rel_path).suffix.lower() in (".js", ".css", ".svg", ".ico", ".png", ".map"):
            self.send_error(HTTPStatus.NOT_FOUND, "Static asset not found")
        else:
            index_file = STATIC_DIR / "index.html"
            if index_file.is_file():
                self._serve_html_bytes(index_file.read_bytes(), csp=SPA_CSP)
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Static index file not found")

    def _handle_sse_events(self) -> None:
        if not self.broker:
            self._send_error_json("Live sync unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
            return
        q = self.broker.subscribe()
        if q is None:
            self._send_error_json("Too many live sync subscribers", HTTPStatus.SERVICE_UNAVAILABLE)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self._send_security_headers()
        self.end_headers()

        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=15.0)
                    self.wfile.write(msg.encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.broker.unsubscribe(q)

    def do_POST(self) -> None:
        if not self._validate_request_security(state_changing=True):
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        body, err_status, err_msg = self._read_body_json()
        if body is None:
            self._send_error_json(err_msg or "Invalid JSON payload", err_status or HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/parse-listing":
            text = body.get("text", "")
            if not isinstance(text, str):
                self._send_error_json("'text' must be a string", HTTPStatus.BAD_REQUEST)
                return
            if len(text) > MAX_LISTING_CHARS:
                self._send_error_json(f"Listing text exceeds {MAX_LISTING_CHARS} characters", HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"claims": parse_listing_claims(text)})
            return

        if path == "/api/bargaining-advice":
            findings = body.get("findings", [])
            if not isinstance(findings, list):
                self._send_error_json("'findings' must be an array", HTTPStatus.BAD_REQUEST)
                return
            try:
                battery_wear = body.get("battery_wear_pct")
                wear_val = float(battery_wear) if battery_wear is not None else None
                if wear_val is not None and not math.isfinite(wear_val):
                    raise ValueError("non-finite battery_wear_pct")
                raw_media_errors = body.get("media_errors")
                media_errs = int(raw_media_errors) if raw_media_errors is not None else None
                asking = body.get("asking_price")
                asking_val = float(asking) if asking is not None else None
                if asking_val is not None and not math.isfinite(asking_val):
                    raise ValueError("non-finite asking_price")
            except (TypeError, ValueError):
                self._send_error_json("Invalid numeric fields in bargaining payload", HTTPStatus.BAD_REQUEST)
                return

            def optional_bool(name: str) -> bool | None:
                value = body.get(name)
                if value is not None and not isinstance(value, bool):
                    raise ValueError(f"{name} must be true, false, or null")
                return value

            try:
                ram_match = optional_bool("ram_match")
                storage_match = optional_bool("storage_match")
                thermal_throttling = optional_bool("thermal_throttling")
            except ValueError as error:
                self._send_error_json(str(error), HTTPStatus.BAD_REQUEST)
                return

            advice = suggest_bargaining_discount(
                findings=findings,
                ram_match=ram_match,
                storage_match=storage_match,
                battery_wear_pct=wear_val,
                thermal_throttling=thermal_throttling,
                media_errors=media_errs,
                asking_price=asking_val,
            )
            self._send_json(advice)
            return

        if path in ("/api/benchmark/cpu-pulse", "/api/fan/profile") and body.get("consent") is not True:
            self._send_error_json("Explicit operator consent is required", HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/benchmark/cpu-pulse":
            try:
                raw_duration = body.get("duration", 5.0)
                if isinstance(raw_duration, bool):
                    raise ValueError("boolean duration")
                duration = float(raw_duration)
                if not math.isfinite(duration):
                    raise ValueError("non-finite duration")
            except (TypeError, ValueError):
                self._send_error_json("'duration' must be a finite number", HTTPStatus.BAD_REQUEST)
                return
            try:
                result = run_cpu_pulse(duration_seconds=duration, collector=get_collector())
                self._send_json(result)
            except Exception:
                self._send_error_json("Thermal pulse failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/fan/profile":
            profile = body.get("profile")
            if not profile or not isinstance(profile, str) or len(profile) > 64:
                self._send_error_json("Payload must contain a valid string 'profile'", HTTPStatus.BAD_REQUEST)
                return
            try:
                res = get_collector().set_fan_profile(profile)
                if res.get("success"):
                    self._send_json(res)
                else:
                    self._send_error_json(res.get("error", "Failed to switch fan profile"), HTTPStatus.BAD_REQUEST)
            except Exception:
                self._send_error_json("Fan profile switch failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/export/portable":
            raw_sid = body.get("session_id")
            if not raw_sid or not isinstance(raw_sid, str):
                self._send_error_json("Missing 'session_id'", HTTPStatus.BAD_REQUEST)
                return
            session = self.db.get_session(raw_sid)
            if not session:
                self._send_error_json("Session not found", HTTPStatus.NOT_FOUND)
                return
            safe_sid = sanitize_session_id(raw_sid, fallback="session")
            report = redact_sensitive(session["report"])
            is_portable = is_portable_mode() if self.portable is None else self.portable
            reports_dir = get_reports_dir(portable=is_portable).resolve()
            html_path = (reports_dir / f"inspection-{safe_sid}.html").resolve()
            json_path = (reports_dir / f"inspection-{safe_sid}.json").resolve()
            if not html_path.is_relative_to(reports_dir) or not json_path.is_relative_to(reports_dir):
                self._send_error_json("Invalid export target path", HTTPStatus.BAD_REQUEST)
                return
            html_path.write_text(to_html(report), encoding="utf-8")
            json_path.write_text(to_json(report), encoding="utf-8")
            self._send_json({
                "success": True,
                "session_id": session["id"],
                "html_file": html_path.name,
                "json_file": json_path.name,
                "directory": str(reports_dir),
            })
            return

        if path == "/api/inspect/live":
            claims = body.get("claims")
            if claims is None:
                claims = {}
            elif not isinstance(claims, dict):
                self._send_error_json("'claims' must be an object", HTTPStatus.BAD_REQUEST)
                return
            operator_notes = body.get("operator_notes")
            if operator_notes is not None and not isinstance(operator_notes, str):
                self._send_error_json("'operator_notes' must be a string", HTTPStatus.BAD_REQUEST)
                return
            if isinstance(operator_notes, str):
                operator_notes = operator_notes[:4000]

            try:
                snapshot = get_collector().collect_snapshot(claims=claims)
                report = analyze_snapshot(snapshot)
                full_record = self._save_session_record(snapshot, report, operator_notes)
                self._send_json(full_record, status=HTTPStatus.CREATED)
            except Exception:
                self._send_error_json("Live collection failed", HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/inspect/snapshot":
            snapshot = body.get("snapshot")
            operator_notes = body.get("operator_notes")
            if not isinstance(snapshot, dict):
                self._send_error_json("Payload must contain a 'snapshot' object", HTTPStatus.BAD_REQUEST)
                return
            if operator_notes is not None and not isinstance(operator_notes, str):
                self._send_error_json("'operator_notes' must be a string", HTTPStatus.BAD_REQUEST)
                return
            if isinstance(operator_notes, str):
                operator_notes = operator_notes[:4000]

            try:
                report = analyze_snapshot(snapshot)
                full_record = self._save_session_record(snapshot, report, operator_notes)
                self._send_json(full_record, status=HTTPStatus.CREATED)
            except ValueError as exc:
                self._send_error_json(str(exc), HTTPStatus.BAD_REQUEST)
            except Exception:
                self._send_error_json("Snapshot analysis failed", HTTPStatus.BAD_REQUEST)
            return

        if path.startswith("/api/sessions/") and path.endswith("/manual"):
            parts = path.strip("/").split("/")
            if len(parts) == 4:
                session_id = unquote(parts[2])
                check_name = body.get("check_name")
                status = body.get("status")
                notes = body.get("notes")

                if not isinstance(check_name, str) or not VALID_CHECK_NAME_RE.match(check_name):
                    self._send_error_json("Invalid 'check_name'", HTTPStatus.BAD_REQUEST)
                    return
                if not isinstance(status, str) or status not in ALLOWED_MANUAL_STATUSES:
                    self._send_error_json(
                        f"Invalid 'status'. Allowed: {', '.join(sorted(ALLOWED_MANUAL_STATUSES))}",
                        HTTPStatus.BAD_REQUEST,
                    )
                    return
                if notes is not None and not isinstance(notes, str):
                    self._send_error_json("'notes' must be a string", HTTPStatus.BAD_REQUEST)
                    return

                session = self.db.get_session(session_id)
                if not session:
                    self._send_error_json("Session not found", HTTPStatus.NOT_FOUND)
                    return

                self.db.record_manual_check(session_id, check_name, status, notes[:2000] if notes else None)
                updated = self.db.get_manual_checks(session_id)
                self._send_json({"manual_checks": updated})
                return

        self._send_error_json("Unknown endpoint", HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:
        if not self._validate_request_security(state_changing=True):
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path.startswith("/api/sessions/"):
            session_id = unquote(path[len("/api/sessions/"):])
            deleted = self.db.delete_session(session_id)
            if not deleted:
                self._send_error_json("Session not found", HTTPStatus.NOT_FOUND)
                return
            self._send_json({"success": True, "id": session_id})
            return

        self._send_error_json("Unknown endpoint", HTTPStatus.NOT_FOUND)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    db: Database | None = None,
    portable: bool | None = None,
    broker: EventBroker | None = None,
    desktop_mode: bool = False,
    allow_remote: bool = False,
) -> ThreadingHTTPServer:
    if not allow_remote and not _is_loopback_host(host):
        raise ValueError(
            f"Refusing to bind non-loopback host '{host}' without explicit allow_remote=True."
        )
    database = db or Database(get_default_db_path(portable=portable))
    event_broker = broker or EventBroker()
    database.add_listener(event_broker.publish)

    def handler_factory(*args: Any, **kwargs: Any) -> InspectorRequestHandler:
        return InspectorRequestHandler(
            *args,
            db=database,
            portable=portable,
            broker=event_broker,
            server_host=host,
            desktop_mode=desktop_mode,
            **kwargs,
        )

    return _XflashHTTPServer((host, port), handler_factory)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    db: Database | None = None,
    portable: bool | None = None,
    open_browser: bool = False,
    initial_query: str = "",
    desktop_mode: bool = False,
    allow_remote: bool = False,
) -> None:
    try:
        server = create_server(
            host=host,
            port=port,
            db=db,
            portable=portable,
            desktop_mode=desktop_mode,
            allow_remote=allow_remote,
        )
    except OSError:
        if port == 0:
            raise
        # If default port is occupied (e.g. a second desktop click), bind a free loopback port.
        server = create_server(
            host=host,
            port=0,
            db=db,
            portable=portable,
            desktop_mode=desktop_mode,
            allow_remote=allow_remote,
        )
    actual_port = server.server_address[1]
    mode_label = "USB PORTABLE" if (is_portable_mode() if portable is None else portable) else "NORMAL SYSTEM"
    target_url = f"http://{host}:{actual_port}/?{initial_query}" if initial_query else f"http://{host}:{actual_port}"
    print(f"Xflash Diagnostics [{mode_label}] running locally at: {target_url}")
    print("Press Ctrl+C to stop.")

    if open_browser:
        import webbrowser

        def _open() -> None:
            import time
            time.sleep(0.4)
            webbrowser.open(target_url)

        threading.Thread(target=_open, daemon=True).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server cleanly...")
    finally:
        server.server_close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run Xflash local diagnostic server")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")
    parser.add_argument("--portable", action="store_true", help="Run in USB portable mode")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically launch web browser")
    cli_args = parser.parse_args()

    run_server(
        host=cli_args.host,
        port=cli_args.port,
        portable=cli_args.portable,
        open_browser=not cli_args.no_browser,
    )
