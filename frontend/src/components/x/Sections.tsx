import { useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import { Download, LoaderCircle, Play, Printer, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { XButton } from "@/components/x/Button";
import { ClaimsComparison, Coverage, FindingsList } from "@/components/x/Diagnostics";
import {
  DataRows,
  EngineNotice,
  ExpertOnly,
  PageHeader,
  Panel,
  QuickCheckRecorder,
  RawData,
  SessionRequired,
  StatusBadge,
  sessionFindings,
} from "@/components/x/ui";
import {
  computeBatteryHealth,
  computeMemoryGib,
  computeStorageTotalGb,
  decodeNvmeCriticalWarning,
  isSyntheticSession,
  normalizeNetworkAdapters,
  normalizeThermals,
} from "@/lib/inspection-evidence";
import { physicalChecks } from "@/lib/buyer-evidence";
import { useXflash } from "@/lib/xflash";
import {
  exportUrl,
  xflashApi,
  type CpuPulseResult,
  type FanProfiles,
  type FanTelemetry,
  type NetworkData,
  type PortsData,
  type Session,
  type SessionSummary,
  type SystemExtended,
} from "@/lib/xflash-api";

export function ProductSection({ id, label }: { id: string; label: string }) {
  const { session, lens } = useXflash();
  const expert = lens === "expert";

  return (
    <main className="x-main" id="main-content">
      <PageHeader
        eyebrow={expert ? "Expert diagnostic view" : "Buyer inspection guide"}
        title={label}
        description={descriptions[id] ?? "Evidence from your current inspection, with unavailable measurements kept explicit."}
      />
      <EngineNotice />
      {id === "history" ? (
        <History />
      ) : id === "safety" ? (
        <Safety />
      ) : id === "ports" ? (
        <Ports />
      ) : id === "cooling" ? (
        <Cooling />
      ) : id === "os" ? (
        <OperatingSystem session={session} />
      ) : !session ? (
        <SessionRequired area={label.toLowerCase()} />
      ) : id === "findings" ? (
        <FindingsPage session={session} />
      ) : id === "claims" ? (
        <ClaimsComparison session={session} />
      ) : id === "certificate" ? (
        <Certificate session={session} />
      ) : id === "storage" ? (
        <StorageSection session={session} />
      ) : id === "hardware" ? (
        <HardwareProfile session={session} />
      ) : (
        <HardwareProfile session={session} />
      )}
    </main>
  );
}

const descriptions: Record<string, string> = {
  storage: "Drive capacity, reported wear, and controller evidence. Missing SMART data is not a clean bill of health.",
  claims: "Compare the seller’s listing against the measured hardware.",
  ports: "Read connected devices, then physically test each connector for power, data, and fit.",
  cooling: "Read fan sensors and run a bounded 5-second CPU workload only when you choose to.",
  os: "Boot firmware, operating system, clean-wipe age hint, and account sign-out reminders.",
  hardware: "Complete processor, memory, display, graphics, and battery profile for this inspection.",
  findings: "All diagnostic findings with evidence, buyer impact, and recommended next actions.",
  history: "Inspections saved locally by your Xflash engine.",
  safety: "Local evidence, read-only boundaries, and in-person safety checks.",
  certificate: "A printable inspection record—never a warranty or guarantee of condition.",
};

function StorageSection({ session }: { session: Session }) {
  const { lens } = useXflash();
  const expert = lens === "expert";
  const devices = session.snapshot.storage?.devices ?? [];
  const storageFindings = sessionFindings(session).filter((f) => /storage|nvme|drive/i.test(f.component + f.code));

  return (
    <div className="space-y-6">
      <div className="x-tool-grid">
        {devices.length ? (
          devices.map((drive, i) => {
            const capGb = drive.capacity_gb ?? (drive.capacity_bytes ? Math.round((drive.capacity_bytes / 1e9) * 10) / 10 : undefined);
            const decodedWarn = decodeNvmeCriticalWarning(drive.nvme_critical_warning);
            return (
              <Panel key={i} title={drive.model ?? `Drive ${i + 1}`}>
                <DataRows
                  data={
                    expert
                      ? {
                          ...drive,
                          capacity_decimal_gb: capGb,
                          nvme_critical_warning_decoded: decodedWarn.length ? decodedWarn.join(", ") : "0 (none)",
                        }
                      : {
                          capacity: capGb !== undefined ? `${capGb} GB` : undefined,
                          drive_type: drive.protocol?.toUpperCase(),
                          rated_endurance_used: drive.nvme_percentage_used !== undefined ? `${drive.nvme_percentage_used}%` : undefined,
                          media_errors: drive.media_errors,
                          self_test: drive.self_test_status,
                        }
                  }
                />
                <ExpertOnly>
                  <RawData data={drive} label="Raw drive record" />
                </ExpertOnly>
              </Panel>
            );
          })
        ) : (
          <Panel title="Storage">
            <DataRows data={{}} />
          </Panel>
        )}
      </div>
      <Panel title="Storage findings">
        <FindingsList session={{ ...session, report: { ...session.report, findings: storageFindings } }} emptyTitle="No storage findings in this inspection" emptyDescription="This does not mean storage passed. Review device availability, controller access, and the engine coverage matrix." />
      </Panel>
    </div>
  );
}

function HardwareProfile({ session }: { session: Session }) {
  const { lens } = useXflash();
  const expert = lens === "expert";
  const snap = session.snapshot;
  const memGib = computeMemoryGib(snap.memory);
  const stoGb = computeStorageTotalGb(snap.storage);
  const batPct = computeBatteryHealth(snap.battery);

  if (!expert) {
    return (
      <Panel title="This laptop’s measured specifications">
        <DataRows
          data={{
            model: snap.system?.["model"],
            vendor: snap.system?.["vendor"],
            processor: snap.cpu?.["model"],
            graphics: snap.gpu?.["model"],
            memory: memGib !== undefined ? `${memGib.toFixed(1)} GiB` : undefined,
            storage: stoGb !== undefined ? `${Math.round(stoGb)} GB` : undefined,
            screen: snap.display?.["resolution"],
            battery_capacity: batPct !== undefined ? `${batPct.toFixed(1)}%` : undefined,
            battery_cycles: snap.battery?.cycle_count,
            reported_maximum_capacity_pct: snap.battery?.reported_maximum_capacity_pct,
          }}
        />
      </Panel>
    );
  }

  return (
    <div className="x-tool-grid">
      {(["system", "cpu", "gpu", "memory", "display", "battery", "ac_adapter", "system_extended"] as const).map((key) => (
        <Panel key={key} title={key.replace(/_/g, " ").toUpperCase()}>
          <DataRows data={(snap[key] ?? {}) as Record<string, unknown>} />
          <RawData label="JSON" data={snap[key] ?? null} />
        </Panel>
      ))}
    </div>
  );
}

function OperatingSystem({ session }: { session: Session | null }) {
  const { lens } = useXflash();
  const expert = lens === "expert";
  const [liveExt, setLiveExt] = useState<SystemExtended | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const ext = liveExt ?? session?.snapshot.system_extended ?? null;

  const queryExt = async () => {
    setBusy(true);
    setError("");
    try {
      setLiveExt(await xflashApi.systemExtended());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read extended OS metadata.");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!ext) void queryExt();
  }, []);

  return (
    <div className="space-y-6">
      <div className="x-button-row">
        <XButton className="x-btn" disabled={busy} onClick={() => void queryExt()}>
          {busy ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
          Refresh OS & firmware probe
        </XButton>
      </div>
      {error && (
        <p role="alert" className="x-inline-error">
          {error}
        </p>
      )}
      <Panel title="Operating system & boot firmware">
        <DataRows
          data={
            expert
              ? { ...(session?.snapshot.system ?? {}), ...(ext ?? {}) }
              : {
                  operating_system: ext?.os_pretty_name ?? ext?.os_name,
                  version: ext?.os_version,
                  boot_firmware: ext?.boot_firmware,
                  install_age_estimate: ext?.os_install_age_estimate,
                  clean_wipe_hint: ext?.refurbish_status,
                  model: session?.snapshot.system?.["model"],
                }
          }
        />
        <ExpertOnly>{ext && <RawData data={ext} label="Extended OS JSON" />}</ExpertOnly>
      </Panel>
      <Panel title="Seller sign-out & clean-wipe reminder">
        <p className="x-section-intro">
          Xflash does not wipe disks, bypass encryption, or certify a clean installation. Before paying, confirm that BitLocker /
          FileVault / LUKS keys are cleared, no seller Microsoft/Apple/MDM organization lock remains, and recovery media works.
        </p>
      </Panel>
    </div>
  );
}

function FindingsPage({ session }: { session: Session }) {
  const [filter, setFilter] = useState<"all" | "high" | "warning" | "other">("all");
  const all = sessionFindings(session);
  const filtered = all.filter((f) => {
    if (filter === "high") return f.severity === "critical" || f.severity === "high";
    if (filter === "warning") return f.severity === "warning";
    if (filter === "other") return f.severity === "info" || f.severity === "inconclusive";
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="x-button-row">
        {(
          [
            ["all", `All (${all.length})`],
            ["high", "Critical & High"],
            ["warning", "Warnings"],
            ["other", "Info & Inconclusive"],
          ] as const
        ).map(([key, text]) => (
          <XButton key={key} className={`x-btn ${filter === key ? "x-selected" : ""}`} onClick={() => setFilter(key)}>
            {text}
          </XButton>
        ))}
      </div>
      <FindingsList session={{ ...session, report: { ...session.report, findings: filtered } }} emptyTitle={filter === "all" ? "No automatic findings recorded" : `No findings in the ${filter} filter`} emptyDescription={`${all.length - filtered.length} finding(s) remain outside this filter. Choose All to review them.`} />
    </div>
  );
}

function History() {
  const { setSession, session, engineState, lens } = useXflash();
  const expert = lens === "expert";
  const [rows, setRows] = useState<SessionSummary[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refresh = async () => {
    setBusy(true);
    setError("");
    try {
      setRows((await xflashApi.sessions()).sessions);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load history.");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (engineState === "connected") void refresh();
  }, [engineState]);

  const open = async (id: string) => {
    try {
      setSession(await xflashApi.session(id));
      toast.success("Inspection loaded.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not load inspection.");
    }
  };

  const remove = async (id: string) => {
    if (!window.confirm(`Delete inspection ${id}? This cannot be undone.`)) return;
    try {
      await xflashApi.deleteSession(id);
      setRows((current) => current.filter((row) => row.id !== id));
      if (session?.id === id) setSession(null);
      toast.success("Inspection deleted.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not delete inspection.");
    }
  };

  return (
    <section>
      <div className="x-button-row">
        <XButton className="x-btn" disabled={busy} onClick={() => void refresh()}>
          {busy ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
          Refresh history
        </XButton>
        <Link to="/" className="x-btn">
          Current inspection
        </Link>
      </div>
      {error && (
        <p role="alert" className="x-warning-text">
          {error}
        </p>
      )}
      {!rows.length && <p className="x-muted">{busy ? "Loading inspections…" : "No saved inspections found."}</p>}
      <div id="historyTableBody" className="x-history-list">
        {rows.map((row) => (
          <article key={row.id} className="x-history-row">
            <div>
              <h2>{row.system_model || row.id}</h2>
              <p>
                {row.created_at ? new Date(row.created_at).toLocaleString() : row.id}
                {expert && ` · ${row.id} · ${row.finding_count ?? 0} findings`}
              </p>
              <StatusBadge status={row.risk_state} />
            </div>
            <div className="x-button-row">
              <XButton className="x-btn" onClick={() => void open(row.id)}>
                Load inspection
              </XButton>
              <a className="x-btn" href={exportUrl(row.id, "html")} target="_blank" rel="noreferrer">
                <Download />
                HTML
              </a>
              {expert && (
                <a className="x-btn" href={exportUrl(row.id, "json")} target="_blank" rel="noreferrer">
                  <Download />
                  JSON
                </a>
              )}
              <XButton className="x-btn x-icon-btn" aria-label={`Delete inspection ${row.id}`} onClick={() => void remove(row.id)}>
                <Trash2 />
              </XButton>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function Ports() {
  const { lens } = useXflash();
  const expert = lens === "expert";
  const [ports, setPorts] = useState<PortsData | null>(null);
  const [net, setNet] = useState<NetworkData | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const readPorts = async () => {
    setBusy(true);
    setError("");
    try {
      const [p, n] = await Promise.all([xflashApi.ports(), xflashApi.network()]);
      setPorts(p);
      setNet(n);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not query ports and network interfaces.");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void readPorts();
  }, []);

  const usbList = ports?.usb ?? [];
  const displayList = ports?.display_ports ?? [];
  const adapters = normalizeNetworkAdapters(net ?? undefined);

  return (
    <div className="space-y-6">
      <QuickCheckRecorder checkId="ports_usb_display" />
      <div className="x-button-row">
        <XButton id="refreshPortsBtn" className="x-btn x-btn-p" disabled={busy} onClick={() => void readPorts()}>
          {busy ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
          {busy ? "Scanning ports…" : "Refresh ports & network"}
        </XButton>
      </div>
      {error && (
        <p role="alert" className="x-inline-error">
          {error}
        </p>
      )}
      <div className="x-tool-grid">
        <Panel title="USB & external connectors">
          <div id="usbPortsList">
            {usbList.length === 0 ? (
              <p className="x-muted">No USB devices reported by the local query.</p>
            ) : (
              <DataRows
                data={Object.fromEntries(
                  usbList.map((u, idx) => [
                    u.port_id || `USB ${idx + 1}`,
                    expert ? `${u.product} (${u.manufacturer}) · ${u.speed_label || u.speed_mbps || "N/A"}` : `${u.product} · ${u.device_type ?? "USB"}`,
                  ]),
                )}
              />
            )}
          </div>
          <ExpertOnly>{ports && <RawData data={ports} label="Raw ports JSON" />}</ExpertOnly>
        </Panel>

        <Panel title="Display outputs, AC & network">
          <DataRows
            data={{
              ac_charging: ports?.ac_charging ? (ports.ac_charging.online ? "Online / Charging" : "On battery") : "Unavailable",
              display_outputs: displayList.length ? displayList.map((d) => `${d.connector || d.name} (${d.status})`).join(", ") : "None detected",
              network_adapters: adapters.length ? adapters.map((a) => `${a.interface} [${a.state}]`).join(", ") : "None detected",
            }}
          />
          <ExpertOnly>{net && <RawData data={net} label="Raw network JSON" />}</ExpertOnly>
        </Panel>
      </div>
    </div>
  );
}

function Cooling() {
  const { lens, session, setLastPulse } = useXflash();
  const expert = lens === "expert";
  const thermals = normalizeThermals(session?.snapshot.thermals);
  const [fans, setFans] = useState<FanTelemetry | null>(null);
  const [profiles, setProfiles] = useState<FanProfiles | null>(null);
  const [pulse, setPulse] = useState<CpuPulseResult | null>(null);
  const [consent, setConsent] = useState(false);
  const [busyFans, setBusyFans] = useState(false);
  const [busyPulse, setBusyPulse] = useState(false);
  const [error, setError] = useState("");

  const readFans = async () => {
    setBusyFans(true);
    setError("");
    try {
      const [f, p] = await Promise.all([xflashApi.fans(), xflashApi.fanProfiles()]);
      setFans(f);
      setProfiles(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read fan telemetry.");
    } finally {
      setBusyFans(false);
    }
  };

  useEffect(() => {
    void readFans();
  }, []);

  const switchProfile = async (choice: string) => {
    try {
      const confirmed = window.confirm(`Change this laptop’s thermal profile to “${choice}”? This changes a system setting and may affect fan speed and power use.`);
      if (!confirmed) return;
      const res = await xflashApi.setFanProfile(choice, confirmed);
      toast.success(`Switched thermal profile to ${res.new_profile ?? choice}.`);
      await readFans();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not switch thermal profile.");
    }
  };

  const runPulse = async () => {
    setBusyPulse(true);
    setError("");
    try {
      const res = await xflashApi.cpuPulse(5, consent);
      setPulse(res);
      setLastPulse(res);
      toast.success(res.status);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CPU pulse failed.");
    } finally {
      setConsent(false);
      setBusyPulse(false);
    }
  };

  const fanList = fans?.fans ?? [];

  return (
    <div className="space-y-6">
      <QuickCheckRecorder checkId="fans_thermals" />
      {error && (
        <p role="alert" className="x-inline-error">
          {error}
        </p>
      )}
      <div className="x-tool-grid">
        <Panel title="Fan & thermal telemetry">
          <div className="x-button-row">
            <XButton id="refreshFansBtn" className="x-btn" disabled={busyFans} onClick={() => void readFans()}>
              {busyFans ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
              Read fan sensors
            </XButton>
          </div>
          {fanList.length === 0 ? (
            <p className="x-muted">No exposed fan RPM sensors found (some OEM controllers hide fan nodes without vendor drivers).</p>
          ) : (
            <DataRows data={Object.fromEntries(fanList.map((f, i) => [f.label || `Fan ${i + 1}`, typeof f.rpm === "number" ? `${f.rpm} RPM` : "Unavailable"]))} />
          )}
          {thermals.zones.length > 0 && (
            <div className="mt-4 border-t border-x-line pt-4">
              <DataRows
                data={Object.fromEntries(thermals.zones.map((z) => [z.type || z.zone, `${z.temp_c}°C`]))}
              />
            </div>
          )}
          {profiles && (
            <div className="mt-4 border-t border-x-line pt-4">
              <p className="x-muted">
                Platform profile: <strong>{profiles.current}</strong> ({profiles.supported ? "supported" : "read-only / unsupported"})
              </p>
              <ExpertOnly>
                {profiles.choices.length > 0 && (
                  <div className="x-button-row">
                    {profiles.choices.map((choice) => (
                      <XButton
                        key={choice}
                        id={choice === "performance" ? "btnFanPerformance" : undefined}
                        className={`x-btn ${profiles.current === choice ? "x-selected" : ""}`}
                        disabled={!profiles.supported}
                        onClick={() => void switchProfile(choice)}
                      >
                        {choice}
                      </XButton>
                    ))}
                  </div>
                )}
                {fans && <RawData data={{ fans, profiles }} label="Raw fan & profile JSON" />}
              </ExpertOnly>
            </div>
          )}
        </Panel>

        <Panel title="5-second CPU cooling pulse">
          <p className="x-section-intro">
            Runs a bounded 5-second arithmetic workload on the inspected host. Stop if the laptop is damaged, swollen, or already overheating.
          </p>
          <label className="x-consent">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />I confirm the laptop is safe to briefly load for 5 seconds.
          </label>
          <div className="x-button-row">
            <XButton id="runPulseBtn" className="x-btn x-btn-p" disabled={!consent || busyPulse} onClick={() => void runPulse()}>
              {busyPulse ? <LoaderCircle className="animate-spin" /> : <Play />}
              {busyPulse ? "Running 5s pulse…" : "Run 5-second pulse"}
            </XButton>
          </div>
          {pulse && (
            <>
              <DataRows
                data={
                  expert
                    ? { ...pulse }
                    : {
                        result: pulse.status,
                        peak_temperature: pulse.sensor_available ? `${pulse.peak_temp_c}°C` : "Sensor unavailable",
                        temperature_rise: pulse.sensor_available ? `+${pulse.temp_rise_c}°C` : "Sensor unavailable",
                        throttling_detected: pulse.throttle_detected,
                      }
                }
              />
              <ExpertOnly>
                <RawData data={pulse} label="Raw pulse telemetry" />
              </ExpertOnly>
            </>
          )}
        </Panel>
      </div>
    </div>
  );
}

function Certificate({ session }: { session: Session }) {
  const { lens } = useXflash();
  const expert = lens === "expert";
  const synthetic = isSyntheticSession(session);
  const findings = sessionFindings(session);
  const manual = session.manual_checks ?? {};

  return (
    <section className="x-certificate">
      <div className="x-button-row x-no-print">
        <XButton className="x-btn x-btn-p" onClick={() => window.print()}>
          <Printer />
          {expert ? "Print technical report" : "Print seller inspection record"}
        </XButton>
        <a className="x-btn" href={exportUrl(session.id, "html")} target="_blank" rel="noreferrer">
          <Download />
          Full engine HTML
        </a>
        {expert && (
          <a className="x-btn" href={exportUrl(session.id, "json")} target="_blank" rel="noreferrer">
            <Download />
            Full engine JSON
          </a>
        )}
      </div>

      <h2>{expert ? "Xflash Technical Diagnostic Report" : "Xflash Buyer Inspection Record"}</h2>
      {synthetic && <StatusBadge status="not_run">Synthetic JSON fixture — not live hardware</StatusBadge>}

      <DataRows
        data={{
          model: session.system_model ?? session.snapshot.system?.["model"],
          collected_at: session.created_at,
          verdict_state: session.report.risk_state,
          notes: session.operator_notes,
          ...(expert ? { inspection_id: session.id, generated_by: session.report.generated_by } : {}),
        }}
      />

      <h3>{expert ? "Diagnostic findings" : "Hardware concerns & observations"}</h3>
      <FindingsList session={session} />

      <h3>Listing vs. measured hardware</h3>
      <ClaimsComparison session={session} />

      {expert && (
        <>
          <h3>Engine coverage matrix</h3>
          <Coverage session={session} />
        </>
      )}

      <h3>Physical inspection checklist</h3>
      <DataRows
        data={Object.fromEntries(
          physicalChecks.map((check) => {
            const entry = manual[check.id];
            return [check.title, entry ? `${entry.status}${entry.notes ? ` (${entry.notes})` : ""}` : "not_tested"];
          }),
        )}
      />

      <h3>Limitations</h3>
      <p>
        Results apply only to the measurements supplied at the time of inspection ({findings.length} finding(s) recorded). Unavailable or
        untested checks remain untested. Physical condition, battery swelling, and seller ownership still require in-person verification.
      </p>
      {session.report.limitations?.map((item) => (
        <p key={item}>{item}</p>
      ))}
    </section>
  );
}

function Safety() {
  const { lens } = useXflash();
  const expert = lens === "expert";
  return (
    <div className="x-safety">
      <QuickCheckRecorder checkId="chassis_battery_swelling" />
      <h2>Evidence, not reassurance</h2>
      <p>
        A live inspection evaluates the computer running the local Xflash engine. Missing, permission-denied, or unsupported hardware fields
        never count as a pass.
      </p>
      <h2>Read-only & offline by default</h2>
      <p>
        Xflash makes zero external network requests, never uploads hardware data, and excludes disk wipes, firmware writes, and destructive
        storage stress tests from the inspection path.
      </p>
      <h2>Physical safety stop conditions</h2>
      <p>
        Stop testing immediately if the chassis bulges, the trackpad is pushed upward by a swollen battery, a burnt odor is present, or
        abnormal electrical sparking occurs.
      </p>
      {expert && (
        <>
          <h2>Collector & protocol caveats (Expert)</h2>
          <p>
            Storage SMART/NVMe counters vary across vendors and USB/RAID/RST bridges. Battery health is controller-estimated and can lag behind
            actual cell capacity. Fan RPM visibility depends on exposed hwmon/WMI ACPI drivers.
          </p>
        </>
      )}
    </div>
  );
}
