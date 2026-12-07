import { describe, expect, it } from "vitest";
import {
  computeBatteryHealth,
  computeMemoryGib,
  computeStorageTotalGb,
  decodeNvmeCriticalWarning,
  isSyntheticSession,
  mediaErrorSummary,
  normalizeNetworkAdapters,
  normalizeThermals,
} from "@/lib/inspection-evidence";
import { normalizeProbe, type Session } from "@/lib/xflash-api";

describe("Honest inspection evidence", () => {
  it("identifies synthetic fixtures even with generated session IDs", () => {
    const session: Session = {
      id: "INSP-123",
      operator_notes: "Synthetic fixture only",
      snapshot: { inspection: { id: "SYNTHETIC-DEMO-001" }, battery: { source: "synthetic fixture" } },
      report: {},
    };
    expect(isSyntheticSession(session)).toBe(true);
  });

  it("does not label unmarked live hardware as synthetic", () => {
    expect(
      isSyntheticSession({
        id: "LINUX-COLLECT-1000",
        snapshot: { system: { model: "ThinkPad" }, battery: { source: "linux-sysfs:/sys/class/power_supply/BAT0" } },
        report: {},
      }),
    ).toBe(false);
  });

  it("preserves missing media-error evidence instead of inventing zero", () => {
    expect(mediaErrorSummary(undefined)).not.toBe(mediaErrorSummary(0));
    expect(mediaErrorSummary(3)).toContain("3");
  });

  it("preserves absent probe capacities instead of inventing zero", () => {
    const snapshot = normalizeProbe({ model: "Laptop" });
    expect(snapshot.memory?.total_gib).toBeUndefined();
    expect(snapshot.storage?.total_capacity_gb).toBeUndefined();
  });

  it("normalizes measured Windows capacities exactly", () => {
    const snapshot = normalizeProbe({ model: "Laptop", ram_gib: 16, storage_gb: 512 });
    expect(snapshot.memory?.total_gib).toBe(16);
    expect(snapshot.storage?.total_capacity_gb).toBe(512);
  });

  it("computes Linux storage and memory capacities from byte counters", () => {
    expect(computeMemoryGib({ total_bytes: 16 * 1024 ** 3 })).toBeCloseTo(16, 2);
    expect(computeStorageTotalGb({ devices: [{ capacity_bytes: 512_000_000_000 }] })).toBeCloseTo(512, 1);
    expect(computeBatteryHealth({ design_capacity_mwh: 60000, full_charge_capacity_mwh: 43200 })).toBeCloseTo(72, 1);
  });

  it("decodes NVMe critical warning bitmasks and normalizes thermals and network shapes", () => {
    expect(decodeNvmeCriticalWarning(0)).toEqual([]);
    expect(decodeNvmeCriticalWarning(5)).toEqual([
      "Available spare below threshold",
      "NVM subsystem reliability degraded",
    ]);
    expect(normalizeThermals([{ zone: "z0", type: "cpu", temp_c: 55 }]).cpuTempC).toBe(55);
    expect(normalizeNetworkAdapters({ interfaces: [{ interface: "Wi-Fi", state: "Connected" }] })).toHaveLength(1);
  });
});
