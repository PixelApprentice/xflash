"""Read only allowlisted fields from one native macOS System Information query."""
import json
import platform
import re

from .base import safe_exec
from .inventory import UnsupportedCollector, empty_inventory


def _first(data, key):
    rows = data.get(key)
    return rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else {}


def _label(value):
    return value.strip() if isinstance(value, str) and 0 < len(value.strip()) <= 128 else None


def _profile():
    res = safe_exec(["/usr/sbin/system_profiler", "-json", "SPHardwareDataType", "SPPowerDataType"],
                    timeout_seconds=12, max_bytes=256_000)
    if res.timed_out:
        return {}, "timed_out"
    if res.returncode == 127:
        return {}, "unsupported"
    if res.returncode == 126 or "permission denied" in res.stderr.lower():
        return {}, "permission_denied"
    if res.returncode:
        return {}, "unavailable"
    try:
        data = json.loads(res.stdout)
    except (ValueError, RecursionError):
        return {}, "parse_error"
    return (data, "available") if isinstance(data, dict) else ({}, "parse_error")


class MacOSCollector(UnsupportedCollector):
    platform_id = "macos"

    def collect_system_extended(self):
        version = platform.mac_ver()[0]
        return {"os_name": "macOS", "os_version": version or None,
                "os_pretty_name": f"macOS {version}".strip(), "source": "platform.mac_ver"}

    def _inventory(self):
        data = empty_inventory()
        for section in data.values():
            if isinstance(section, dict):
                section["availability"] = "unsupported"
        profile, state = _profile()
        hw = _first(profile, "SPHardwareDataType")
        source = "system_profiler:SPHardwareDataType"
        model = _label(hw.get("machine_name"))
        cpu = _label(hw.get("chip_type")) or _label(hw.get("cpu_type"))
        raw = _label(hw.get("physical_memory"))
        size = re.fullmatch(r"([1-9][0-9]{0,3}) GB", raw or "")
        missing = state if state != "available" else ("parse_error" if not hw else "unavailable")
        data["system_extended"] = self.collect_system_extended()
        data["system"] = {**super().collect_system(), "os_name": "macOS", "model": model or "Unknown",
                          "vendor": "Apple" if model else None, "source": source,
                          "availability": "available" if model else missing}
        data["cpu"] = {"model": cpu, "architecture": platform.machine(), "source": source,
                       "availability": "available" if cpu else missing}
        data["memory"] = {"total_bytes": int(size[1]) * 2**30 if size else None,
                          "raw_value": raw if size else None, "source": source,
                          "availability": "available" if size else ("parse_error" if raw else missing),
                          "confidence": "medium" if size else "low"}
        power = _first(profile, "SPPowerDataType")
        health = power.get("sppower_battery_health_info")
        if isinstance(health, dict):
            cycles = health.get("sppower_battery_cycle_count")
            maximum = health.get("sppower_battery_health_maximum_capacity")
            battery = {}
            if re.fullmatch(r"[0-9]{1,6}", str(cycles)):
                battery.update(cycle_count=int(cycles), raw_cycle_count=cycles)
            if isinstance(maximum, str) and re.fullmatch(r"(100|[0-9]{1,2})%", maximum):
                battery.update(reported_maximum_capacity_pct=int(maximum[:-1]), raw_maximum_capacity=maximum)
            if battery:
                data["battery"] = {**battery, "source": "system_profiler:SPPowerDataType",
                                   "availability": "partial", "confidence": "medium"}
        if data["battery"] is None:
            reason = state if state != "available" else ("parse_error" if health is not None else "unavailable")
            data["collection_errors"] = {"battery": reason}
        return data

    def collect_system(self):
        return self._inventory()["system"]

    def collect_memory(self):
        return self._inventory()["memory"]

    def collect_battery(self):
        return self._inventory()["battery"]
