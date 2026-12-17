"""Windows platform hardware inventory and sensor collector.

Collects hardware diagnostics via native Windows Management Instrumentation (WMI),
Common Information Model (CIM) cmdlets, and Windows performance counters.
Non-destructive, local-only, read-only.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import platform
import re
import shutil
from typing import Any, Callable

from .inventory import Inventory
from .base import CommandResult, safe_exec


def _find_powershell() -> str:
    """Resolve Windows PowerShell or pwsh executable across Win10/11 environments (system path first)."""
    sys_root = os.environ.get("SystemRoot", r"C:\Windows")
    win_ps = os.path.join(sys_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if os.path.isfile(win_ps):
        return win_ps
    prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    pwsh7 = os.path.join(prog_files, "PowerShell", "7", "pwsh.exe")
    if os.path.isfile(pwsh7):
        return pwsh7
    for candidate in ("powershell.exe", "pwsh.exe", "pwsh"):
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return win_ps


def _parse_windows_install_date(raw_val: Any) -> datetime | None:
    """Parse Win32_OperatingSystem.InstallDate from ISO, /Date(ms)/, or DMTF YYYYMMDDHHMMSS."""
    if not raw_val:
        return None
    text = str(raw_val).strip()
    m_epoch = re.search(r"/Date\((-?\d+)", text)
    if m_epoch:
        try:
            ms = int(m_epoch.group(1))
            return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
        except (ValueError, OSError):
            return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    m_dmtf = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})", text)
    if m_dmtf:
        try:
            return datetime(*(int(x) for x in m_dmtf.groups()), tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _run_ps_json(cmd: str, timeout: float = 6.0, executor: Callable[[list[str], float], CommandResult] | None = None) -> Any:
    """Execute a PowerShell command returning JSON-serialized output."""
    exec_fn = executor or (lambda args, to: safe_exec(args, timeout_seconds=to))
    ps_exe = "powershell.exe" if executor is not None else _find_powershell()
    full_cmd = f"[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); $ProgressPreference = 'SilentlyContinue'; try {{ {cmd} | ConvertTo-Json -Compress -Depth 4 }} catch {{ '' }}"
    args = [ps_exe, "-NoProfile", "-NonInteractive", "-Command", full_cmd]
    res = exec_fn(args, timeout)
    if res and getattr(res, "returncode", 1) == 0 and getattr(res, "stdout", None) and res.stdout.strip():
        try:
            return json.loads(res.stdout)
        except json.JSONDecodeError:
            pass
    return None


class WindowsCollector(Inventory):
    """Collector adapter for Windows 10, 11, and 8.1 hardware telemetry."""

    platform_id = "windows"

    def __init__(self, executor: Callable[[list[str], float], CommandResult] | None = None) -> None:
        self._executor = executor

    def _ps(self, cmd: str, timeout: float = 6.0) -> Any:
        return _run_ps_json(cmd, timeout=timeout, executor=self._executor)

    def collect_battery(self) -> dict[str, Any] | None:
        """Collect battery health, cycle count, and design vs actual capacity."""
        data = self._ps("Get-CimInstance Win32_Battery | Select-Object Name, DeviceID, EstimatedChargeRemaining, DesignCapacity, FullChargeCapacity, BatteryStatus")
        if not data:
            return None

        item = data[0] if isinstance(data, list) else data
        design_mwh = item.get("DesignCapacity")
        full_mwh = item.get("FullChargeCapacity")
        charge_pct = item.get("EstimatedChargeRemaining")
        status_code = item.get("BatteryStatus")

        # Win32_Battery often leaves DesignCapacity/FullChargeCapacity null on Win10/11 laptops;
        # fall back to root/wmi ACPI battery classes when either is missing.
        if not design_mwh:
            static_bat = self._ps("Get-CimInstance -Namespace root/wmi -ClassName BatteryStaticData -ErrorAction SilentlyContinue | Select-Object DesignedCapacity, CycleCount")
            if static_bat:
                s_item = static_bat[0] if isinstance(static_bat, list) else static_bat
                if isinstance(s_item, dict) and s_item.get("DesignedCapacity"):
                    design_mwh = s_item.get("DesignedCapacity")
        if not full_mwh:
            full_bat = self._ps("Get-CimInstance -Namespace root/wmi -ClassName BatteryFullChargedCapacity -ErrorAction SilentlyContinue | Select-Object FullChargedCapacity")
            if full_bat:
                f_item = full_bat[0] if isinstance(full_bat, list) else full_bat
                if isinstance(f_item, dict) and f_item.get("FullChargedCapacity"):
                    full_mwh = f_item.get("FullChargedCapacity")

        # In Windows CIM, DesignCapacity and FullChargeCapacity may be reported in mWh or mAh
        health_pct = None
        if full_mwh and design_mwh and design_mwh > 0:
            health_pct = round((float(full_mwh) / float(design_mwh)) * 100.0, 1)

        is_charging = status_code in (6, 7, 8, 9) if status_code in (1, 2, 3, 6, 7, 8, 9) else None

        status_map = {
            1: "Discharging",
            2: "Not charging",
            3: "Full",
            4: "Low",
            5: "Critical",
            6: "Charging",
            7: "Charging",
            8: "Charging",
            9: "Charging",
            10: "Unknown",
            11: "Partially charged",
        }
        status_str = status_map.get(status_code, "Unknown" if status_code is None else f"Status {status_code}")
        if is_charging and status_code in (6, 7, 8, 9):
            status_str = "Charging"

        cycles = None
        cycle_data = self._ps("Get-CimInstance -Namespace root/wmi -ClassName BatteryCycleCount -ErrorAction SilentlyContinue | Select-Object CycleCount")
        if cycle_data:
            item_c = cycle_data[0] if isinstance(cycle_data, list) else cycle_data
            raw_c = item_c.get("CycleCount")
            if raw_c is not None and isinstance(raw_c, (int, float)) and raw_c >= 0:
                cycles = int(raw_c)
        if cycles is None:
            cycle_data = self._ps("Get-CimInstance -Namespace root/wmi -ClassName BatteryStaticData -ErrorAction SilentlyContinue | Select-Object CycleCount")
            if cycle_data:
                item_c = cycle_data[0] if isinstance(cycle_data, list) else cycle_data
                raw_c = item_c.get("CycleCount")
                if raw_c is not None and isinstance(raw_c, (int, float)) and raw_c >= 0:
                    cycles = int(raw_c)

        return {
            "health_pct": health_pct,
            "cycle_count": cycles,
            "full_charge_capacity_mwh": full_mwh,
            "design_capacity_mwh": design_mwh,
            "charge_percentage": charge_pct,
            "is_charging": is_charging,
            "status": status_str,
            "technology": "Li-ion",
            "model": item.get("Name") or item.get("DeviceID"),
            "source": "windows-cim:Win32_Battery",
        }

    def collect_system(self) -> dict[str, Any]:
        """Collect system chassis vendor, model, and BIOS firmware info."""
        cs = self._ps("Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer, Model")
        bios = self._ps("Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion, ReleaseDate, Manufacturer")

        cs_item = cs[0] if isinstance(cs, list) else (cs or {})
        bios_item = bios[0] if isinstance(bios, list) else (bios or {})

        vendor = cs_item.get("Manufacturer") or "Unknown"
        model = cs_item.get("Model") or "Windows PC"
        bios_ver = bios_item.get("SMBIOSBIOSVersion") or "Unknown"
        bios_date = bios_item.get("ReleaseDate") or ""

        return {
            "os_name": "Windows",
            "vendor": vendor,
            "model": model,
            "bios_version": bios_ver,
            "bios_date": str(bios_date)[:10] if bios_date else "Unknown",
            "source": "windows-cim:Win32_ComputerSystem",
        }

    def collect_cpu(self) -> dict[str, Any]:
        """Collect CPU processor specifications and core count."""
        proc = self._ps("Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, Architecture")
        item = proc[0] if isinstance(proc, list) else (proc or {})

        name = (item.get("Name") or "CPU").strip()
        cores = item.get("NumberOfCores")
        threads = item.get("NumberOfLogicalProcessors")
        freq = float(item["MaxClockSpeed"]) if item.get("MaxClockSpeed") else None
        arch_id = item.get("Architecture")

        arch_map = {0: "x86", 9: "x86_64", 5: "ARM", 12: "ARM64"}
        arch = arch_map.get(arch_id, platform.machine() or "x86_64")

        return {
            "model": name,
            "cores": cores,
            "threads": threads,
            "frequency_mhz": freq,
            "architecture": arch,
            "source": "windows-cim:Win32_Processor",
        }

    def collect_memory(self) -> dict[str, Any]:
        """Collect system physical memory capacity."""
        os_mem = self._ps("Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize, FreePhysicalMemory")
        item = os_mem[0] if isinstance(os_mem, list) else (os_mem or {})

        total_kb = item.get("TotalVisibleMemorySize")
        total_bytes = int(total_kb) * 1024 if total_kb else None

        return {
            "total_bytes": total_bytes,
            "available_bytes": int(item.get("FreePhysicalMemory", 0)) * 1024 if item.get("FreePhysicalMemory") else None,
            "source": "windows-cim:Win32_OperatingSystem",
        }

    def collect_storage(self) -> dict[str, Any]:
        """Collect storage disk drives, media types, and capacity."""
        disks = self._ps("Get-CimInstance Win32_DiskDrive | Select-Object Model, Size, MediaType, InterfaceType, Partitions, DeviceID")
        disk_list = disks if isinstance(disks, list) else ([disks] if disks else [])

        total_bytes = 0
        primary_model = "Storage Drive"
        bus_type = None

        # Attempt to query MSFT_StorageReliabilityCounter for SMART/NVMe metrics if available
        reliability_data = self._ps(
            "Get-CimInstance -Namespace root/Microsoft/Windows/Storage -ClassName MSFT_StorageReliabilityCounter -ErrorAction SilentlyContinue | Select-Object DeviceId, Temperature, PowerOnHours, ReadErrorsTotal, WriteErrorsTotal, Wear"
        )
        rel_map = {}
        if reliability_data:
            rel_items = reliability_data if isinstance(reliability_data, list) else [reliability_data]
            for r in rel_items:
                if isinstance(r, dict) and r.get("DeviceId") is not None:
                    rel_map[str(r.get("DeviceId"))] = r

        device_list: list[dict[str, Any]] = []
        for d in disk_list:
            if isinstance(d, dict):
                size = d.get("Size")
                size_bytes = int(size) if str(size).isdigit() and int(size) > 0 else None
                if size_bytes:
                    total_bytes += size_bytes
                model = d.get("Model") or primary_model
                if not primary_model or primary_model == "Storage Drive":
                    primary_model = model
                if d.get("InterfaceType"):
                    bus_type = d.get("InterfaceType")

                bus_lower = (d.get("InterfaceType") or "storage").lower()
                model_lower = model.lower()
                proto = "nvme" if ("nvme" in bus_lower or "nvme" in model_lower) else (
                    "sata" if ("sata" in bus_lower or "sata" in model_lower or "ide" in bus_lower) else "storage"
                )

                dev_id = d.get("DeviceID")
                match = re.search(r"PHYSICALDRIVE([0-9]+)$", str(dev_id), re.I)
                rel = rel_map.get(match[1], {}) if match else {}
                counters = {key: rel[key] for key in (
                    "Temperature", "PowerOnHours", "ReadErrorsTotal", "WriteErrorsTotal", "Wear"
                ) if type(rel.get(key)) is int and rel[key] >= 0}

                device_list.append({
                    "model": model,
                    "device_node": dev_id,
                    "capacity_bytes": size_bytes,
                    "protocol": proto,
                    "source": "windows-cim:Win32_DiskDrive",
                    "windows_reliability": counters,
                    "nvme_percentage_used": None,
                    "nvme_critical_warning": None,
                    "media_errors": None,
                    "power_on_hours": counters.get("PowerOnHours"),
                    "available_spare": None,
                    "temperature_c": counters.get("Temperature"),
                    "self_test_status": "unverified",
                })

        cap_gb = round(total_bytes / (1000 ** 3), 1) if total_bytes > 0 and all(d["capacity_bytes"] for d in device_list) else None

        return {
            "devices": device_list,
            "model": primary_model,
            "capacity_gb": cap_gb,
            "bus_type": bus_type,
            "percentage_used": device_list[0].get("nvme_percentage_used") if device_list else None,
            "media_errors": device_list[0].get("media_errors") if device_list else None,
            "source": "windows-cim:Win32_DiskDrive",
        }

    def collect_thermals(self) -> dict[str, Any]:
        """Collect thermal zone temperatures via WMI MSAcpi_ThermalZoneTemperature."""
        tz = self._ps("Get-CimInstance -Namespace 'root/wmi' -ClassName 'MSAcpi_ThermalZoneTemperature' | Select-Object InstanceName, CurrentTemperature, CriticalTripPoint")
        items = tz if isinstance(tz, list) else ([tz] if tz else [])

        zones: list[dict[str, Any]] = []

        for item in items:
            if isinstance(item, dict):
                raw_k = item.get("CurrentTemperature")
                name = item.get("InstanceName") or "ThermalZone"
                if raw_k and raw_k > 0:
                    # Windows reports MSAcpi temperature in tenths of Kelvin
                    temp_c = round((float(raw_k) - 2732.0) / 10.0, 1)
                    if 0.0 <= temp_c <= 125.0:
                        zones.append({"zone": name, "type": "ACPI Thermal Zone", "temp_c": temp_c})

        avg_temp = round(sum(z["temp_c"] for z in zones) / len(zones), 1) if zones else None
        max_temp = max((z["temp_c"] for z in zones), default=None)

        return {
            "zones": zones,
            "average_temp_c": avg_temp,
            "max_temp_c": max_temp,
            "cpu_temp_c": None,  # ACPI zones do not establish CPU sensor identity.
            "source": "windows-wmi:root/wmi/MSAcpi_ThermalZoneTemperature",
        }

    def collect_fans(self) -> dict[str, Any]:
        """Collect fan speed RPM readings if exposed by OEM ACPI controller."""
        fans = self._ps("Get-CimInstance Win32_Fan | Select-Object Name, DesiredSpeed, VariableSpeed")
        items = fans if isinstance(fans, list) else ([fans] if fans else [])

        fan_list = []
        for i, item in enumerate(items):
            if isinstance(item, dict):
                fan_list.append({
                    "hwmon": "windows-cim",
                    "fan_id": str(i + 1),
                    "label": item.get("Name") or f"Fan {i+1}",
                    "rpm": item.get("DesiredSpeed"),
                    "source": "Win32_Fan",
                })

        return {
            "fans": fan_list,
            "fan_count": len(fan_list),
            "source": "windows-cim:Win32_Fan",
        }

    def collect_ports(self) -> dict[str, Any]:
        """Collect USB connected devices and video output displays."""
        usb = self._ps("Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPClass -eq 'USB' -and $_.Present -eq $true } | Select-Object Name, Manufacturer, DeviceID")
        usb_items = usb if isinstance(usb, list) else ([usb] if usb else [])

        devices = []
        for u in usb_items:
            if isinstance(u, dict) and u.get("Name"):
                devices.append({
                    "product": u.get("Name"),
                    "manufacturer": u.get("Manufacturer") or "USB Vendor",
                    "removable": True,
                    "speed": "USB",
                    "speed_label": "USB Connected",
                    "device_type": "External USB Port",
                })

        video = self._ps("Get-CimInstance Win32_VideoController | Select-Object Name, VideoProcessor, DriverVersion")
        video_items = video if isinstance(video, list) else ([video] if video else [])

        displays = []
        for v in video_items:
            if isinstance(v, dict) and v.get("Name"):
                displays.append({
                    "name": v.get("Name"),
                    "connector": "Internal/External Display",
                    "status": "connected",
                })

        return {
            "usb": devices,
            "display_ports": displays,
            "source": "windows-cim:PnPEntity",
        }

    def collect_network(self) -> dict[str, Any]:
        """Collect wireless and ethernet network hardware interfaces."""
        net = self._ps("Get-CimInstance Win32_NetworkAdapter | Where-Object { $_.PhysicalAdapter -eq $true } | Select-Object Name, Manufacturer, NetConnectionStatus, Speed")
        items = net if isinstance(net, list) else ([net] if net else [])

        adapters = []
        for item in items:
            if isinstance(item, dict) and item.get("Name"):
                name = str(item.get("Name"))
                is_up = item.get("NetConnectionStatus") == 2
                lower = name.lower()
                adapter_type = "Wi-Fi" if ("wi-fi" in lower or "wifi" in lower or "wireless" in lower or "802.11" in lower) else "Ethernet"
                adapters.append({
                    "interface": name,
                    "type": adapter_type,
                    "is_up": is_up,
                    "state": "up" if is_up else "down",
                })

        return {
            "adapters": adapters,
            "interfaces": adapters,
            "source": "windows-cim:Win32_NetworkAdapter",
        }

    def collect_ac_adapter(self) -> dict[str, Any]:
        """Collect AC mains charging status."""
        online = None
        bs = self._ps("Get-CimInstance -Namespace root/wmi -ClassName BatteryStatus -ErrorAction SilentlyContinue | Select-Object PowerOnline")
        if bs:
            item = bs[0] if isinstance(bs, list) else bs
            if "PowerOnline" in item:
                online = bool(item.get("PowerOnline"))
        if online is None:
            bat = self._ps("Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object BatteryStatus")
            if bat:
                item = bat[0] if isinstance(bat, list) else bat
                sc = item.get("BatteryStatus")
                online = sc in (2, 6, 7, 8) if sc is not None else None
        return {
            "name": "AC Adapter",
            "online": online,
            "wattage_w": None,
            "source": "windows-wmi:BatteryStatus",
        }

    def collect_display(self) -> dict[str, Any]:
        """Collect display panel and resolution specs."""
        disp = self._ps("Get-CimInstance Win32_VideoController | Select-Object Name, CurrentHorizontalResolution, CurrentVerticalResolution, CurrentRefreshRate")
        item = disp[0] if isinstance(disp, list) else (disp or {})

        width = item.get("CurrentHorizontalResolution")
        height = item.get("CurrentVerticalResolution")
        hz = item.get("CurrentRefreshRate")
        resolution = f"{width}x{height}" if (width and height) else "Unknown"

        # Query WmiMonitorID for monitor manufacturer and model if available
        edid_data: dict[str, Any] = {}
        mon = self._ps("Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID -ErrorAction SilentlyContinue | Select-Object ManufacturerName, UserFriendlyName")
        if mon:
            m_item = mon[0] if isinstance(mon, list) else mon
            raw_mfg = m_item.get("ManufacturerName")
            raw_model = m_item.get("UserFriendlyName")
            mfg = "".join(chr(c) for c in raw_mfg if isinstance(c, int) and 32 <= c <= 126).strip() if raw_mfg else ""
            model = "".join(chr(c) for c in raw_model if isinstance(c, int) and 32 <= c <= 126).strip() if raw_model else ""
            if mfg or model:
                edid_data["manufacturer"] = mfg or "Display"
                edid_data["model_name"] = model or "Panel"

        # Query WmiMonitorBasicDisplayParams for diagonal screen size if available
        params = self._ps("Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBasicDisplayParams -ErrorAction SilentlyContinue | Select-Object MaxHorizontalImageSize, MaxVerticalImageSize")
        if params:
            p_item = params[0] if isinstance(params, list) else params
            w_cm = p_item.get("MaxHorizontalImageSize")
            h_cm = p_item.get("MaxVerticalImageSize")
            if w_cm and h_cm and w_cm > 0 and h_cm > 0:
                diag_cm = (w_cm ** 2 + h_cm ** 2) ** 0.5
                edid_data["diagonal_inches"] = round(diag_cm / 2.54, 1)

        return {
            "width_px": width,
            "height_px": height,
            "resolution": resolution,
            "refresh_rate_hz": hz,
            "gpu_name": item.get("Name"),
            "edid": edid_data,
            "panel_type": "OLED" if "oled" in str(edid_data.get("model_name", "")).lower() else "LCD",
            "source": "windows-cim:Win32_VideoController",
        }

    def collect_gpu(self) -> dict[str, Any]:
        """Collect primary GPU controller name and driver version."""
        video = self._ps("Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, AdapterRAM")
        item = video[0] if isinstance(video, list) else (video or {})
        return {
            "model": item.get("Name") or "Unknown GPU",
            "driver_version": item.get("DriverVersion"),
            "source": "windows-cim:Win32_VideoController",
        }

    def collect_system_extended(self) -> dict[str, Any]:
        """Collect OS version, kernel build, firmware mode, partition table, and install age estimate."""
        os_info = self._ps("Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, InstallDate, OSArchitecture")
        item = os_info[0] if isinstance(os_info, list) else (os_info or {})

        caption = item.get("Caption") or f"Microsoft Windows {platform.release()}"
        version = item.get("Version") or platform.version()
        build = item.get("BuildNumber") or ""
        arch = item.get("OSArchitecture") or platform.machine()

        boot_firmware = "Unknown"
        partition_table = "Unknown"
        fw_info = self._ps(
            "[PSCustomObject]@{ Firmware = $env:firmware_type; "
            "Part = (Get-Disk -ErrorAction SilentlyContinue | Where-Object { $_.IsBoot -or $_.IsSystem } | Select-Object -First 1 -ExpandProperty PartitionStyle) }"
        )
        if isinstance(fw_info, dict):
            fw_raw = str(fw_info.get("Firmware") or "").strip().upper()
            if fw_raw in ("UEFI", "LEGACY", "BIOS"):
                boot_firmware = "BIOS/MBR" if fw_raw == "LEGACY" else fw_raw
            part_raw = str(fw_info.get("Part") or "").strip().upper()
            if part_raw in ("GPT", "MBR"):
                partition_table = part_raw

        install_dt = _parse_windows_install_date(item.get("InstallDate"))
        if install_dt is not None:
            days_ago = max(0, (datetime.now(timezone.utc) - install_dt).days)
            is_recent = days_ago <= 14
            install_date_str = install_dt.strftime("%Y-%m-%d %H:%M UTC")
            age_est = f"~{days_ago} days ago"
            refurbish_status = (
                "Recent Clean OS Installation (Possible Resale Wipe)"
                if is_recent
                else f"Established OS Installation ({days_ago} days runtime)"
            )
        else:
            days_ago = None
            is_recent = False
            install_date_str = "Unknown"
            age_est = "Unknown"
            refurbish_status = "Installation timestamp unrecorded"

        return {
            "os_name": caption,
            "os_pretty_name": f"{caption} ({build})" if build else caption,
            "os_version": f"{version} (Build {build})" if build else version,
            "cpu_arch": arch,
            "cpu_bits": 64 if "64" in str(arch) else 32,
            "boot_firmware": boot_firmware,
            "partition_table": partition_table,
            "os_install_date": install_date_str,
            "os_install_age_days": days_ago,
            "os_install_age_estimate": age_est,
            "is_recent_wipe": is_recent,
            "refurbish_status": refurbish_status,
            "source": "windows-cim:Win32_OperatingSystem",
        }

    def get_fan_profiles(self) -> dict[str, Any]:
        """Check ACPI fan profiles."""
        return {
            "supported": False,
            "current": "balanced",
            "choices": ["balanced"],
            "reason": "ACPI platform profile switching requires OEM proprietary driver on Windows",
        }

    def set_fan_profile(self, profile: str) -> dict[str, Any]:
        return {
            "success": False,
            "error": "ACPI platform profiles are not switchable via generic Windows APIs.",
        }
