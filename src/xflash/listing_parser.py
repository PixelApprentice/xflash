"""Offline parser for used laptop marketplace listings and evidence-bounded discussion prompts.

Listing text is processed locally. Extracted claims remain user-reviewable claims,
not hardware observations. Discussion prompts never certify a purchase or predict
component failure from a single counter.
"""
from __future__ import annotations

import re
from typing import Any


def parse_listing_claims(text: str) -> dict[str, Any]:
    """Extract standard hardware claims from free-form listing text using heuristics.

    Returns a dict compatible with snapshot claims:
    - model: str
    - ram_gib: int
    - storage_gb: int
    - cpu_model: str
    - gpu_model: str
    - display_resolution: str
    """
    if not text or not isinstance(text, str):
        return {}

    cleaned = text.strip()
    if not cleaned:
        return {}

    claims: dict[str, Any] = {}

    # 1. RAM detection
    # Examples: 16GB RAM, 16 GB DDR4, 32GB Memory, 8GB LPDDR5, RAM: 16GB
    ram_match = re.search(r"\b(\d{1,3})\s*(?:gb|gib|g)\s*(?:ddr\d*|lpddr\d*|ram|memory)?\b", cleaned, re.IGNORECASE)
    if ram_match:
        val = int(ram_match.group(1))
        # Sensible laptop RAM bounds: 2 to 256 GB
        if 2 <= val <= 256:
            claims["ram_gib"] = val

    # 2. Storage detection
    # First check TB matches: 1TB SSD, 2 TB NVMe
    tb_match = re.search(r"\b(\d{1,2})\s*(?:tb|tib)\s*(?:ssd|nvme|pcie|storage|disk|hdd|solid)?\b", cleaned, re.IGNORECASE)
    if tb_match:
        claims["storage_gb"] = int(tb_match.group(1)) * 1000
    else:
        # Check all GB matches to find storage (e.g. 512GB SSD, 256GB, etc.)
        for m in re.finditer(r"\b(\d{2,4})\s*(?:gb|gib)\b(?:\s*(ssd|nvme|pcie|storage|disk|hdd|solid\s*state))?", cleaned, re.IGNORECASE):
            sval = int(m.group(1))
            is_explicit_storage = bool(m.group(2))
            if is_explicit_storage:
                claims["storage_gb"] = sval
                break
            elif sval >= 120 and "storage_gb" not in claims:
                claims["storage_gb"] = sval
            elif "ram_gib" in claims and sval != claims["ram_gib"] and "storage_gb" not in claims:
                claims["storage_gb"] = sval

    # 3. CPU detection
    # Examples: i7-1165G7, i5-1240P, Core i9-12900HK, Ryzen 7 5800H, Ryzen 5 4500U, M1 Pro, M2
    cpu_match = re.search(
        r"\b(?:intel\s+|core\s+)?(i[3579][- ]\d{4,5}[A-Z0-9]{0,4}|core\s+ultra\s+[579][- ]\d{3}[A-Z0-9]{0,3}|ryzen\s+[3579][- ]\d{4}[A-Z0-9]{0,3}|m[1234](?:\s+(?:pro|max|ultra))?)\b",
        cleaned,
        re.IGNORECASE,
    )
    if cpu_match:
        claims["cpu_model"] = cpu_match.group(0).strip()

    # 4. GPU detection
    # Examples: RTX 3050, RTX 3050Ti, GTX 1650, Radeon 680M, Iris Xe
    gpu_match = re.search(
        r"\b((?:rtx|gtx)\s*\d{3,4}(?:\s*ti)?|radeon\s*[\w\d]+|iris\s*xe)\b",
        cleaned,
        re.IGNORECASE,
    )
    if gpu_match:
        claims["gpu_model"] = gpu_match.group(0).strip()

    # 5. Model detection
    # Examples: ThinkPad T14 Gen 2, XPS 15 9520, MacBook Air 13, EliteBook 840, Latitude 5420, Vivobook 15
    model_match = re.search(
        r"\b(ThinkPad\s+[\w\d]+(?:\s+Gen\s+\d+)?|XPS\s+\d{2}(?:\s+\d{4})?|MacBook\s+(?:Air|Pro)(?:\s+\d{2})?|EliteBook\s+\d{3}(?:\s+G\d+)?|Latitude\s+\d{4}|Vivobook\s+[\w\d]+|ZenBook\s+[\w\d]+|Surface\s+(?:Laptop|Pro)\s*\d?)\b",
        cleaned,
        re.IGNORECASE,
    )
    if model_match:
        claims["model"] = model_match.group(0).strip()

    # 6. Display resolution
    res_match = re.search(r"\b(\d{3,4}\s*[xX*]\s*\d{3,4}|FHD|QHD|4K|3\.5K|OLED)\b", cleaned)
    if res_match:
        claims["display_resolution"] = res_match.group(0).strip()

    # 7. Asking price detection ($450, $ 450, 450 USD, Price: $450)
    price_match = re.search(r"(?:\$|USD\s*|price[:\s]*\$?|asking[:\s]*\$?)\s*(\d{2,5})\b", cleaned, re.IGNORECASE)
    if price_match:
        claims["asking_price"] = int(price_match.group(1))

    return claims


def suggest_bargaining_discount(
    findings: list[dict[str, Any]],
    ram_match: bool | None = None,
    storage_match: bool | None = None,
    battery_wear_pct: float | None = None,
    thermal_throttling: bool | None = None,
    media_errors: int | None = None,
    asking_price: float | int | None = None,
) -> dict[str, Any]:
    """Suggest discussion topics and an illustrative adjustment, not a purchase verdict.

    ``None`` means a measurement/comparison was not evaluated; it is never a pass.
    Fixed USD offsets are illustrative prompts, not replacement quotes or market data.
    """
    discount = 0
    points: list[str] = []
    critical_defect = False

    if media_errors is not None and media_errors > 0:
        critical_defect = True
        points.append(
            f"The drive reports {media_errors} media error(s). Investigate with vendor/protocol-appropriate diagnostics; "
            "counter semantics vary and one counter cannot predict drive failure."
        )

    if battery_wear_pct is not None:
        if battery_wear_pct >= 40:
            discount += 75
            points.append(
                f"Reported full-charge capacity is {100 - battery_wear_pct:.0f}% of design capacity. "
                "Discuss battery condition and obtain a local replacement quote if needed."
            )
        elif battery_wear_pct >= 20:
            discount += 45
            points.append(
                f"Reported full-charge capacity is {100 - battery_wear_pct:.0f}% of design capacity. "
                "Controller-reported battery health is an estimate; discuss expected runtime."
            )

    if ram_match is False:
        discount += 50
        points.append("Measured RAM capacity differs from the seller's claim. This is a discrepancy to investigate, not proof of fraud.")
    if storage_match is False:
        discount += 50
        points.append("Measured storage capacity differs from the seller's claim. Review units and all detected drives with the seller.")
    if thermal_throttling is True:
        discount += 40
        points.append("Throttling was observed during the brief workload. Review cooling behavior under your actual workload; this is not a repair diagnosis.")

    for finding in findings:
        if not isinstance(finding, dict):
            continue
        severity = finding.get("severity", "")
        if severity == "critical":
            critical_defect = True
            points.append(f"Critical finding to review: {finding.get('title', 'Unspecified finding')}")
        elif severity in {"warning", "high"}:
            if discount < 150:
                discount += 25
            points.append(f"Review finding: {finding.get('title', 'Unspecified finding')}")

    missing = []
    if ram_match is None:
        missing.append("RAM claim comparison was not evaluated")
    if storage_match is None:
        missing.append("storage claim comparison was not evaluated")
    if battery_wear_pct is None:
        missing.append("battery capacity was not measured")
    if thermal_throttling is None:
        missing.append("controlled thermal/throttling test was not run")
    if media_errors is None:
        missing.append("storage media-error evidence was unavailable")

    asking_val = int(asking_price) if asking_price is not None else None
    has_evidence = bool(points) or any(value is not None for value in (ram_match, storage_match, battery_wear_pct, thermal_throttling, media_errors))
    if not has_evidence:
        verdict_code = "INSUFFICIENT_EVIDENCE"
        summary = "Insufficient evidence for price guidance. Complete the relevant measurements and physical checks first."
        discount = 0
    elif critical_defect:
        verdict_code = "CRITICAL_REVIEW"
        summary = "Critical evidence needs investigation before a purchase or pricing decision. This is not a failure prediction."
    elif discount > 0:
        verdict_code = "DISCUSS_FINDINGS"
        summary = f"Discuss the recorded findings with the seller. An illustrative adjustment of ${discount} is shown below; obtain local quotes before deciding."
    else:
        verdict_code = "NO_PRICE_ADJUSTMENT_EVIDENCE"
        summary = "No price adjustment is suggested by the supplied measurements. This is not a purchase recommendation or complete-condition verdict."

    if missing:
        points.append("Incomplete evidence: " + "; ".join(missing) + ". Missing data is not a pass.")
    points.append("Any adjustment is illustrative, not a live market valuation or repair quote. Physical checks and incomplete coverage still matter.")

    if asking_val is not None and has_evidence:
        fair_offer = max(0, asking_val - discount)
        script = f"The inspection recorded evidence I would like to discuss. Would you consider ${fair_offer}, subject to resolving the incomplete checks and verifying any repair costs?"
    else:
        fair_offer = None
        script = "I would like to review these findings and incomplete checks before discussing a price."

    return {
        "suggested_discount_usd": discount,
        "verdict_code": verdict_code,
        "summary": summary,
        "bargaining_points": points,
        "asking_price_usd": asking_val,
        "fair_offer_usd": fair_offer,
        "negotiation_script": script,
    }
