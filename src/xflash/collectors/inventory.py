"""Common inventory shape for dashboard probes and inspection snapshots."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import platform
import secrets
from typing import Any


def empty_inventory() -> dict[str, Any]:
    return {
        "system": {}, "cpu": {}, "gpu": {}, "memory": {"total_bytes": None},
        "storage": {"devices": []}, "battery": None, "display": None, "ac_adapter": None,
        "thermals": {"zones": []}, "ports": {"usb": [], "display_ports": []},
        "network": {"adapters": []}, "system_extended": {}, "fans": {"fans": []},
        "fan_profiles": {"supported": False, "choices": []},
    }


class Inventory:
    platform_id = "unknown"
    workers = 6

    def _inventory(self) -> dict[str, Any]:
        data = empty_inventory()
        errors = {}
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            jobs = {
                key: pool.submit(getattr(self, "get_fan_profiles" if key == "fan_profiles" else "collect_" + key))
                for key in data
            }
            for key, future in jobs.items():
                try:
                    data[key] = future.result()
                except PermissionError:
                    errors[key] = "permission_denied"
                except (ValueError, TypeError, KeyError, IndexError):
                    errors[key] = "parse_error"
                except OSError:
                    errors[key] = "unavailable"
        if errors:
            data["collection_errors"] = errors
        return data

    def probe_host_specs(self) -> dict[str, Any]:
        data = self._inventory()
        mem = data["memory"]
        total = mem.get("total_bytes")
        mem["total_gib"] = round(total / 2**30, 1) if type(total) is int and total > 0 else None
        return data

    def collect_snapshot(self, claims: dict[str, Any] | None = None) -> dict[str, Any]:
        data = self.probe_host_specs()
        now = datetime.now(timezone.utc)
        prefix = "WIN" if self.platform_id == "windows" else self.platform_id.upper()
        return {
            "schema_version": "1.0",
            "inspection": {
                "id": f"{prefix}-COLLECT-{int(now.timestamp())}-{secrets.token_hex(2)}",
                "collected_at": now.isoformat(), "platform": self.platform_id,
            },
            "claims": claims or {}, **data,
        }


class UnsupportedCollector(Inventory):
    """Basic OS metadata and explicit empty sections for unavailable features."""

    def collect_system(self):
        return {"os_name": platform.system(), "architecture": platform.machine(),
                "kernel_release": platform.release(), "availability": "unsupported"}

    def collect_system_extended(self):
        return {"os_name": platform.system(), "availability": "unsupported"}

    def _inventory(self):
        data = empty_inventory()
        data.update(system=self.collect_system(), system_extended=self.collect_system_extended())
        for value in data.values():
            if isinstance(value, dict):
                value.setdefault("availability", "unsupported")
        return data

    def collect_memory(self):
        return {"total_bytes": None, "availability": "unsupported"}

    def collect_battery(self):
        return None

    def collect_storage(self):
        return {"devices": [], "availability": "unsupported"}

    def collect_thermals(self):
        return {"zones": [], "availability": "unsupported"}

    def collect_ports(self):
        return {"usb": [], "display_ports": [], "availability": "unsupported"}

    def collect_network(self):
        return {"adapters": [], "availability": "unsupported"}

    def collect_fans(self):
        return {"fans": [], "availability": "unsupported"}

    def get_fan_profiles(self):
        return {"supported": False, "choices": []}

    def set_fan_profile(self, profile):
        return {"success": False, "error": "Fan profiles unsupported on this platform"}
