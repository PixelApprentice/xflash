"""Thermal and cooling pulse benchmark module.

Safely tests CPU thermal dissipation and fan response under a 5-second bounded workload.
Cross-platform: runs on Linux and Windows without root/admin privileges.
Enforces non-destructive, read-only integer/float arithmetic calculations.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import time
from typing import Any


def _get_current_cpu_temp(collector: Any) -> float | None:
    """Read current CPU temperature from collector with tolerant fallbacks."""
    if collector is None:
        return None
    try:
        thermals = collector.collect_thermals()
        if not isinstance(thermals, dict):
            return None
        value = thermals.get("cpu_temp_c")
        if type(value) in (int, float) and math.isfinite(value) and 0 < value < 150:
            return float(value)
    except (OSError, ValueError, TypeError):
        return None
    return None


def _get_current_fan_rpm(collector: Any) -> int | None:
    """Read current maximum fan RPM from collector if supported."""
    if collector is None:
        return None
    try:
        fans_data = collector.collect_fans()
        if isinstance(fans_data, dict):
            fans = fans_data.get("fans", [])
            rpms = [f.get("rpm", 0) for f in fans if isinstance(f, dict) and f.get("rpm")]
            if rpms:
                return max(rpms)
    except Exception:
        pass
    return None


def run_cpu_pulse(
    duration_seconds: float = 5.0,
    collector: Any = None,
    worker_count: int | None = None,
) -> dict[str, Any]:
    """Execute a 5-second bounded CPU thermal dissipation test.

    Spawns worker child processes performing non-destructive arithmetic calculations
    to safely generate load across CPU cores, while dynamically sampling thermal sensors
    to measure peak rise and ramp rate.
    """
    duration = max(1.0, min(10.0, float(duration_seconds)))
    if worker_count is None:
        cpu_count = os.cpu_count() or 2
        # Use between 2 and 4 worker processes to distribute load across cores safely
        workers = max(2, min(cpu_count, 4))
    else:
        workers = max(1, min(worker_count, 8))

    initial_temp = _get_current_cpu_temp(collector)
    initial_fan = _get_current_fan_rpm(collector)

    # Frozen executables cannot launch a Python worker with "-c".
    result = {
        "duration_seconds": 0.0, "worker_count": 0,
        "initial_temp_c": initial_temp, "peak_temp_c": None, "temp_rise_c": None,
        "thermal_ramp_rate": None, "initial_fan_rpm": initial_fan,
        "peak_fan_rpm": None, "fan_rpm_rise": None, "sensor_available": False,
        "throttle_detected": None,
    }
    if initial_temp is None or initial_temp >= 95:
        return {**result, "status": "INCONCLUSIVE — CPU temperature unavailable or too high to start"}
    if getattr(sys, "frozen", False):
        return {**result, "status": "INCONCLUSIVE — CPU pulse requires the Python distribution"}

    worker_script = (
        "import time, math\n"
        f"end = time.monotonic() + {duration!r}\n"
        "x = 1.0\n"
        "while time.monotonic() < end:\n"
        "    for _ in range(25000):\n"
        "        x = math.sin(x) * 1.0001 + 0.123\n"
    )
    procs: list[subprocess.Popen] = []
    peak = initial_temp
    peak_fan = initial_fan
    started = time.monotonic()
    try:
        for _ in range(workers):
            procs.append(subprocess.Popen(
                [sys.executable, "-c", worker_script],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            ))
        result["worker_count"] = len(procs)
        while time.monotonic() - started < duration:
            time.sleep(0.25)
            temp = _get_current_cpu_temp(collector)
            if temp is None:
                return {**result, "status": "INCONCLUSIVE — CPU temperature reading lost"}
            peak = max(peak, temp)
            if peak >= 95:
                break
            fan = _get_current_fan_rpm(collector)
            if fan is not None:
                peak_fan = max(fan, peak_fan) if peak_fan is not None else fan
        if peak < 95 and any(proc.wait(timeout=1.5) != 0 for proc in procs):
            return {**result, "status": "INCONCLUSIVE — CPU worker failed"}
    except (OSError, subprocess.TimeoutExpired):
        return {**result, "status": "INCONCLUSIVE — CPU worker unavailable or timed out"}
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=1.5)

    elapsed = time.monotonic() - started
    rise = round(peak - initial_temp, 1)
    if peak >= 95:
        status = "WARNING — Stopped at the 95°C temperature limit"
    elif rise >= 25:
        status = "WARNING — Rapid temperature rise observed"
    else:
        status = "Completed — Brief sample only. Throttling was not measured."
    return {
        **result, "duration_seconds": round(elapsed, 2), "peak_temp_c": peak,
        "temp_rise_c": rise, "thermal_ramp_rate": round(rise / elapsed, 2),
        "peak_fan_rpm": peak_fan,
        "fan_rpm_rise": peak_fan - initial_fan if initial_fan is not None else None,
        "sensor_available": True, "status": status,
    }
