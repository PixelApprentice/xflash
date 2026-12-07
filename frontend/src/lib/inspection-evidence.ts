import type {
  Battery,
  Finding,
  NetworkAdapter,
  NetworkData,
  Session,
  Snapshot,
  ThermalZone,
  Thermals,
} from "@/lib/xflash-api";

/** Explicit fixture markers distinguish imported/synthetic JSON fixtures from live hardware inspections. */
export function isSyntheticSession(session: Session): boolean {
  const inspId = session.snapshot.inspection?.id ?? "";
  return (
    session.id.includes("SYNTHETIC") ||
    session.id.includes("SAMPLE") ||
    inspId.includes("SYNTHETIC") ||
    inspId.includes("SAMPLE") ||
    session.operator_notes?.toLowerCase().includes("synthetic") === true ||
    session.snapshot.battery?.source?.toLowerCase().includes("synthetic") === true
  );
}

export function mediaErrorSummary(errors: number | undefined): string {
  return errors === undefined ? "Media errors unavailable" : `${errors} reported media errors`;
}

export function computeBatteryHealth(battery: Battery | null | undefined): number | undefined {
  if (!battery) return undefined;
  if (
    typeof battery.design_capacity_mwh === "number" &&
    Number.isFinite(battery.design_capacity_mwh) &&
    battery.design_capacity_mwh > 0 &&
    typeof battery.full_charge_capacity_mwh === "number" &&
    Number.isFinite(battery.full_charge_capacity_mwh) &&
    battery.full_charge_capacity_mwh >= 0
  ) {
    return (battery.full_charge_capacity_mwh / battery.design_capacity_mwh) * 100;
  }
  const fallback = battery.health_percentage ?? battery.health_pct;
  return typeof fallback === "number" && Number.isFinite(fallback) ? fallback : undefined;
}

export function computeStorageTotalGb(storage: Snapshot["storage"] | undefined): number | undefined {
  if (!storage) return undefined;
  if (storage.devices && storage.devices.length > 0) {
    const withBytes = storage.devices.filter((d) => typeof d.capacity_bytes === "number" && d.capacity_bytes > 0);
    if (withBytes.length > 0) {
      return withBytes.reduce((sum, d) => sum + (d.capacity_bytes ?? 0), 0) / 1e9;
    }
    const withGb = storage.devices.filter((d) => typeof d.capacity_gb === "number" && d.capacity_gb > 0);
    if (withGb.length > 0) {
      return withGb.reduce((sum, d) => sum + (d.capacity_gb ?? 0), 0);
    }
  }
  const direct = storage.total_capacity_gb ?? storage.capacity_gb;
  return typeof direct === "number" && Number.isFinite(direct) && direct > 0 ? direct : undefined;
}

export function computeMemoryGib(memory: Snapshot["memory"] | undefined): number | undefined {
  if (!memory) return undefined;
  if (typeof memory.total_bytes === "number" && Number.isFinite(memory.total_bytes) && memory.total_bytes > 0) {
    return memory.total_bytes / 1024 ** 3;
  }
  if (typeof memory.total_gib === "number" && Number.isFinite(memory.total_gib) && memory.total_gib > 0) {
    return memory.total_gib;
  }
  return undefined;
}

const NVME_WARNING_BITS: Array<[number, string]> = [
  [0, "Available spare below threshold"],
  [1, "Temperature threshold exceeded"],
  [2, "NVM subsystem reliability degraded"],
  [3, "Media placed in read-only mode"],
  [4, "Volatile memory backup device failed"],
  [5, "Persistent memory region degraded"],
];

export function decodeNvmeCriticalWarning(mask: number | undefined): string[] {
  if (typeof mask !== "number" || !Number.isInteger(mask) || mask <= 0) return [];
  return NVME_WARNING_BITS.filter(([bit]) => (mask & (1 << bit)) !== 0).map(([, label]) => label);
}

export function normalizeThermals(thermals: Thermals | undefined): {
  zones: ThermalZone[];
  cpuTempC: number | undefined;
  maxTempC: number | undefined;
  averageTempC: number | undefined;
  source?: string;
} {
  if (!thermals) return { zones: [], cpuTempC: undefined, maxTempC: undefined, averageTempC: undefined };
  if (Array.isArray(thermals)) {
    const temps = thermals.map((z) => z.temp_c).filter((t) => typeof t === "number" && Number.isFinite(t));
    return {
      zones: thermals,
      cpuTempC: temps.length ? Math.max(...temps) : undefined,
      maxTempC: temps.length ? Math.max(...temps) : undefined,
      averageTempC: temps.length ? temps.reduce((a, b) => a + b, 0) / temps.length : undefined,
    };
  }
  const zones = Array.isArray(thermals.zones) ? thermals.zones : [];
  return {
    zones,
    cpuTempC: typeof thermals.cpu_temp_c === "number" ? thermals.cpu_temp_c : undefined,
    maxTempC: typeof thermals.max_temp_c === "number" ? thermals.max_temp_c : undefined,
    averageTempC: typeof thermals.average_temp_c === "number" ? thermals.average_temp_c : undefined,
    ...(thermals.source ? { source: thermals.source } : {}),
  };
}

export function normalizeNetworkAdapters(network: NetworkData | undefined): NetworkAdapter[] {
  if (!network) return [];
  if (Array.isArray(network.adapters)) return network.adapters;
  if (Array.isArray(network.interfaces)) return network.interfaces;
  return [];
}

/** Derive plain-English buyer impact for a finding without inventing unverified claims. */
export function buyerImpactText(finding: Finding): string {
  const code = finding.code;
  if (code === "BATTERY_CAPACITY_DEPLETED") {
    return "This battery holds no usable charge. Expect to replace the battery immediately and test whether the laptop stays powered off the charger.";
  }
  if (code === "BATTERY_CAPACITY_DEGRADATION") {
    return "Shorter unplugged battery life and earlier battery replacement cost. Factor replacement battery pricing into your offer.";
  }
  if (code === "LOW_CYCLES_HIGH_DEGRADATION") {
    return "Cycle count and wear do not match cleanly—this can happen after a replacement pack, counter reset, or heat aging. Verify runtime in person.";
  }
  if (code === "STORAGE_CAPACITY_CLAIM_MISMATCH" || code === "STORAGE_CAPACITY_SMALL_MISMATCH") {
    return "Detected physical drive size is smaller than the listing stated. Confirm whether the drive was swapped or listed inaccurately.";
  }
  if (code === "RAM_CLAIM_MISMATCH" || code === "RAM_CLAIM_SMALL_MISMATCH") {
    return "Usable system memory is lower than advertised. Check BIOS/hardware-reserved memory or whether a RAM stick is missing.";
  }
  if (code === "NVME_CRITICAL_WARNING" || code === "STORAGE_SELF_TEST_NOT_CLEAN" || code === "STORAGE_UNCORRECTABLE_ERRORS" || code === "STORAGE_PENDING_SECTORS") {
    return "Controller reports active drive errors or a failed health test. Replacing the SSD adds cost and risks data loss.";
  }
  if (code === "STORAGE_MEDIA_ERRORS" || code === "STORAGE_REALLOCATED_SECTORS") {
    return "The drive has logged past media/sector errors. Inspect full logs and confirm whether errors are growing before buying.";
  }
  if (code === "NVME_RATED_ENDURANCE_REACHED" || code === "NVME_HIGH_ENDURANCE_USAGE") {
    return "Heavy lifetime write wear reported by the SSD controller. Budget for a future SSD replacement if keeping this laptop long-term.";
  }
  if (finding.severity === "inconclusive") {
    return "This check could not be completed from the available data. Do not assume this component passed.";
  }
  return "Verify this item directly with the seller before finalizing payment.";
}
