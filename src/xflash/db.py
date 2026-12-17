"""Offline SQLite database layer for inspection session persistence.

Stores each inspection in a single normalized `sessions` table containing full
snapshot, analysis report, and manual check JSON payloads (zero external deps).
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Generator

from .presentation import redact_sensitive, sanitize_session_id


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_portable_dir() -> Path:
    """Return the base directory for portable mode (where .portable or repository root is located)."""
    env_dir = os.environ.get("XFLASH_PORTABLE_DIR") or os.environ.get("AEGIS_PORTABLE_DIR")
    if env_dir:
        return Path(env_dir).resolve()

    current = Path(__file__).resolve().parent
    for parent in [current, current.parent, current.parent.parent, current.parent.parent.parent]:
        if (parent / ".portable").is_file() or (parent / "autorun.inf").is_file():
            return parent

    return Path.cwd().resolve()


def is_portable_mode() -> bool:
    """Return True if portable mode is requested via env, flag, or marker file."""
    if os.environ.get("XFLASH_PORTABLE") in ("1", "true", "yes", "on"):
        return True
    if os.environ.get("AEGIS_PORTABLE") in ("1", "true", "yes", "on"):
        return True
    if os.environ.get("LAPTOP_INSPECTOR_PORTABLE") in ("1", "true", "yes", "on"):
        return True
    return (get_portable_dir() / ".portable").is_file()


def get_default_db_path(portable: bool | None = None) -> Path:
    """Resolve database path depending on portable vs normal system mode."""
    if portable is None:
        portable = is_portable_mode()

    if portable:
        p_dir = get_portable_dir()
        if (p_dir / "aegis_data" / "inspections.sqlite3").is_file() and not (p_dir / "xflash_data" / "inspections.sqlite3").is_file():
            return p_dir / "aegis_data" / "inspections.sqlite3"
        return p_dir / "xflash_data" / "inspections.sqlite3"

    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "xflash" / "inspections.sqlite3"
    return Path.home() / ".local" / "share" / "xflash" / "inspections.sqlite3"


def get_reports_dir(portable: bool | None = None) -> Path:
    """Return the directory where generated inspection reports are saved."""
    if portable is None:
        portable = is_portable_mode()

    if portable:
        p_dir = get_portable_dir()
        if (p_dir / "aegis_reports").is_dir() and not (p_dir / "xflash_reports").is_dir():
            p = p_dir / "aegis_reports"
        else:
            p = p_dir / "xflash_reports"
    else:
        p = Path.home() / "Documents" / "Xflash_Reports"
    p.mkdir(parents=True, exist_ok=True)
    return p


class Database:
    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None or str(db_path) == ":memory:":
            self.db_path = ":memory:"
        else:
            resolved = Path(db_path).resolve()
            resolved.parent.mkdir(parents=True, exist_ok=True)
            self.db_path = str(resolved)

        self._lock = threading.RLock()
        self._listeners: list[Callable[[str, str], None]] = []
        self._init_db()

    def add_listener(self, callback: Callable[[str, str], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[str, str], None]) -> None:
        with self._lock:
            self._listeners = [cb for cb in self._listeners if cb is not callback]

    def _notify(self, event_type: str, session_id: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb(event_type, session_id)
            except Exception:
                pass

    @contextmanager
    def _connection(self, *, write: bool = False) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.db_path, timeout=15.0, isolation_level=None if write else "")
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000;")
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE;")
                yield conn
                if conn.in_transaction:
                    conn.execute("COMMIT;")
            else:
                with conn:
                    yield conn
        except Exception:
            if write and conn.in_transaction:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._lock:
            if self.db_path != ":memory:":
                init_conn = sqlite3.connect(self.db_path, timeout=15.0, isolation_level=None)
                try:
                    init_conn.execute("PRAGMA busy_timeout = 5000;")
                    init_conn.execute("PRAGMA journal_mode = WAL;")
                    init_conn.execute("PRAGMA synchronous = NORMAL;")
                finally:
                    init_conn.close()
            with self._connection(write=True) as conn:
                conn.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    operator_notes TEXT,
                    risk_state TEXT NOT NULL,
                    finding_count INTEGER NOT NULL,
                    system_model TEXT,
                    platform TEXT,
                    snapshot_json TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    manual_checks_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_created ON sessions(created_at DESC);
                """)

                # Migrate legacy 5-table DBs into the single `sessions` table.
                cols = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
                if "manual_checks_json" not in cols:
                    conn.execute("ALTER TABLE sessions ADD COLUMN manual_checks_json TEXT NOT NULL DEFAULT '{}' ")

                legacy_tables = {
                    row["name"]
                    for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                if "manual_checks" in legacy_tables:
                    grouped: dict[str, dict[str, dict[str, Any]]] = {}
                    for row in conn.execute("SELECT session_id, check_name, status, notes, checked_at FROM manual_checks").fetchall():
                        grouped.setdefault(row["session_id"], {})[row["check_name"]] = {
                            "status": row["status"],
                            "notes": row["notes"],
                            "checked_at": row["checked_at"],
                        }
                    for sid, checks in grouped.items():
                        conn.execute(
                            "UPDATE sessions SET manual_checks_json = ? WHERE id = ?",
                            (json.dumps(checks, ensure_ascii=False), sid),
                        )
                for obsolete in ("claims", "findings", "coverage", "manual_checks"):
                    if obsolete in legacy_tables:
                        conn.execute(f"DROP TABLE IF EXISTS {obsolete}")

    def save_session(
        self,
        snapshot: dict[str, Any],
        report: dict[str, Any],
        operator_notes: str | None = None,
    ) -> str:
        fallback_id = f"INSP-{int(datetime.now(timezone.utc).timestamp())}-{secrets.token_hex(2)}"
        raw_id = (snapshot.get("inspection") or {}).get("id") or report.get("inspection_id")
        session_id = sanitize_session_id(raw_id, fallback=fallback_id)
        safe_snapshot = redact_sensitive(snapshot)
        safe_report = redact_sensitive(report)
        system = safe_snapshot.get("system") or {}
        now = _iso_now()

        system_model = system.get("model") or system.get("product_name")
        platform = system.get("platform") or system.get("os_name")

        with self._lock:
            with self._connection(write=True) as conn:
                conn.execute(
                    """
                    INSERT INTO sessions (
                        id, created_at, updated_at, operator_notes,
                        risk_state, finding_count, system_model, platform,
                        snapshot_json, report_json, manual_checks_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}')
                    ON CONFLICT(id) DO UPDATE SET
                        updated_at = excluded.updated_at,
                        operator_notes = excluded.operator_notes,
                        risk_state = excluded.risk_state,
                        finding_count = excluded.finding_count,
                        system_model = excluded.system_model,
                        platform = excluded.platform,
                        snapshot_json = excluded.snapshot_json,
                        report_json = excluded.report_json
                    """,
                    (
                        session_id,
                        now,
                        now,
                        operator_notes,
                        safe_report.get("risk_state", "unknown"),
                        safe_report.get("finding_count", len(safe_report.get("findings", []))),
                        system_model,
                        platform,
                        json.dumps(safe_snapshot, ensure_ascii=False),
                        json.dumps(safe_report, ensure_ascii=False),
                    ),
                )
        self._notify("session_saved", session_id)
        return session_id

    def get_latest_session(self) -> dict[str, Any] | None:
        rows = self.list_sessions(limit=1)
        if not rows:
            return None
        return self.get_session(rows[0]["id"])

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                return None

            snapshot = redact_sensitive(json.loads(row["snapshot_json"]))
            report = redact_sensitive(json.loads(row["report_json"]))
            manual_checks = json.loads(row["manual_checks_json"] or "{}")

            return {
                "id": row["id"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "operator_notes": row["operator_notes"],
                "risk_state": row["risk_state"],
                "finding_count": row["finding_count"],
                "system_model": row["system_model"],
                "platform": row["platform"],
                "snapshot": snapshot,
                "report": report,
                "claims": snapshot.get("claims") or {},
                "findings": report.get("findings") or [],
                "coverage": report.get("coverage") or {},
                "manual_checks": manual_checks,
            }

    def list_sessions(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, updated_at, operator_notes, risk_state, finding_count, system_model, platform
                FROM sessions
                ORDER BY updated_at DESC, created_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_manual_check(
        self,
        session_id: str,
        check_name: str,
        status: str,
        notes: str | None = None,
    ) -> None:
        now = _iso_now()
        with self._lock:
            with self._connection(write=True) as conn:
                row = conn.execute("SELECT manual_checks_json FROM sessions WHERE id = ?", (session_id,)).fetchone()
                if not row:
                    raise sqlite3.IntegrityError(f"Unknown session_id: {session_id}")
                checks = json.loads(row["manual_checks_json"] or "{}")
                checks[check_name] = {
                    "status": status,
                    "notes": notes,
                    "checked_at": now,
                }
                conn.execute(
                    "UPDATE sessions SET manual_checks_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(checks, ensure_ascii=False), now, session_id),
                )
        self._notify("manual_updated", session_id)

    def get_manual_checks(self, session_id: str) -> dict[str, dict[str, Any]]:
        with self._connection() as conn:
            row = conn.execute("SELECT manual_checks_json FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                return {}
            return json.loads(row["manual_checks_json"] or "{}")

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            with self._connection(write=True) as conn:
                cursor = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
                deleted = cursor.rowcount > 0
        if deleted:
            self._notify("session_deleted", session_id)
        return deleted
