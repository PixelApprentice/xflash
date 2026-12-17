"""Shared privacy redaction, ID sanitization, and verdict/impact presentation helpers.

Pure standard-library helpers shared across CLI, TUI, database, and report exporters
to keep wording consistent and prevent accidental identifier leakage or duplication.
"""
from __future__ import annotations

import re
from typing import Any

SENSITIVE_KEY_PATTERN = re.compile(
    r"serial|uuid|host_?name|user_?name|wwn|imei|machine_?id|nguid|eui_?64|(^|_)mac(_addr(ess)?)?($|_)",
    re.IGNORECASE,
)

SAFE_SESSION_ID_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")
_ANSI_OR_CTRL_RE = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[@-Z\\-_]|[\x00-\x08\x0b-\x1f\x7f-\x9f]"
)


def sanitize_terminal_text(value: Any) -> str:
    """Strip ANSI escape sequences and control characters from untrusted terminal text."""
    text = "" if value is None else str(value)
    return _ANSI_OR_CTRL_RE.sub("", text)


def sanitize_session_id(raw: Any, fallback: str = "INSP-SESSION") -> str:
    """Restrict session IDs to safe path-free ASCII characters."""
    if not isinstance(raw, str):
        return fallback
    cleaned = SAFE_SESSION_ID_PATTERN.sub("_", raw.strip()).strip("._-")
    if not cleaned or ".." in cleaned:
        return fallback
    return cleaned[:96]


def redact_sensitive(value: Any, *, key: str | None = None) -> Any:
    """Recursively redact serial numbers, UUIDs, hostnames, usernames, and MAC addresses."""
    if key is not None and SENSITIVE_KEY_PATTERN.search(key):
        return "(redacted)"
    if isinstance(value, dict):
        return {k: redact_sensitive(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_sensitive(item) for item in value]
    return value


def verdict_summary(report: dict[str, Any]) -> tuple[str, str, str]:
    """Return (level_key, headline, description) for a report risk_state.

    level_key is one of: 'pass', 'warn', 'fail', 'unsure'.
    """
    state = str(report.get("risk_state") or "inconclusive").lower()
    raw_count = report.get("finding_count")
    if not isinstance(raw_count, int):
        findings = report.get("findings")
        raw_count = len(findings) if isinstance(findings, list) else 0

    if state in ("pass", "no_detected_anomaly_in_evaluated_checks"):
        return (
            "pass",
            "PASSED — LOW RISK",
            "Observed hardware telemetry aligns with expectations. No critical faults identified.",
        )
    if state in ("review", "warning"):
        return (
            "warn",
            f"REVIEW DISCREPANCIES ({raw_count} Finding{'s' if raw_count != 1 else ''})",
            f"{raw_count} spec discrepancy or wear issue detected. Inspect findings below for negotiation leverage.",
        )
    if state in ("high", "high_risk"):
        return (
            "fail",
            f"MATERIAL ANOMALIES DETECTED ({raw_count} Findings)",
            "Significant hardware wear or specification shortfall detected. Caution advised.",
        )
    if state == "critical":
        return (
            "fail",
            "CRITICAL HARDWARE FAULT",
            "Severe hardware failure or component controller warning detected! Purchase discouraged.",
        )
    return (
        "unsure",
        "INCONCLUSIVE TELEMETRY",
        "Insufficient measurements collected to certify hardware health.",
    )


def finding_buyer_impact(component: str, rule_id: str) -> tuple[str, str]:
    """Return (why_it_matters, fallback_action) for a component/rule pair."""
    comp = component.lower()
    rid = rule_id.lower()
    if "battery" in comp or "battery" in rid:
        return (
            "Reduced runtime away from AC power; replacement battery cost may range from $40–$100.",
            "Test drain speed under load. Request a battery replacement credit or discount from seller.",
        )
    if "storage" in comp or "nvme" in rid or "media_error" in rid:
        return (
            "Drive sector instability or capacity shortfall limits usable storage and risks data corruption.",
            "Back up critical data immediately; negotiate price down by the cost of a replacement NVMe SSD.",
        )
    if "memory" in comp or "ram" in rid:
        return (
            "Installed RAM is lower than advertised, reducing multitasking capabilities.",
            "Verify whether RAM is soldered or socketed; request seller supply missing SODIMM module or discount.",
        )
    if "cpu" in comp or "thermal" in rid:
        return (
            "Processor frequency or thermal throttling may constrain peak sustained performance.",
            "Inspect fan exhaust for dust blockages and verify thermal paste condition.",
        )
    return (
        "Component behavior diverges from factory baseline or seller claims.",
        "Inspect component in Advanced Mode telemetry before completing purchase.",
    )
