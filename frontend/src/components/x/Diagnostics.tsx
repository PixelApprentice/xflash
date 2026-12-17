import { XButton } from "@/components/x/Button";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "@tanstack/react-router";
import { Check, Download, LoaderCircle, Play, Printer, Save, ScanLine, Sparkles, Terminal, Upload, Usb } from "lucide-react";
import { toast } from "sonner";
import { exportUrl, xflashApi, type Claims, type Session, type Snapshot } from "@/lib/xflash-api";
import { useXflash } from "@/lib/xflash";
import {
  computeBatteryHealth,
  computeMemoryGib,
  computeStorageTotalGb,
  decodeNvmeCriticalWarning,
  isSyntheticSession,
  mediaErrorSummary,
  normalizeThermals,
} from "@/lib/inspection-evidence";
import { BuyerProgress, BuyerReadiness, BuyerReview } from "./BuyerReview";
import { physicalChecks } from "@/lib/buyer-evidence";
import {
  DataRows,
  EmptyState,
  EngineNotice,
  FindingCard,
  Gauge,
  PageHeader,
  Panel,
  RawData,
  StatusBadge,
  formatValue,
  labelize,
  sessionFindings,
} from "@/components/x/ui";

type ClaimFields = {
  model: string;
  ram: string;
  storage: string;
  cpu: string;
  gpu: string;
  display: string;
  askingPrice: string;
  listingUrl: string;
  notes: string;
};

const emptyFields: ClaimFields = {
  model: "",
  ram: "",
  storage: "",
  cpu: "",
  gpu: "",
  display: "",
  askingPrice: "",
  listingUrl: "",
  notes: "",
};

function fieldsFromSnapshot(snapshot: Snapshot | null, notes = ""): ClaimFields {
  if (!snapshot) return { ...emptyFields, notes };
  const rawPrice = snapshot.claims?.asking_price ?? snapshot.claims?.price;
  return {
    model: String(snapshot.claims?.model ?? ""),
    ram: snapshot.claims?.ram_gib !== undefined ? String(snapshot.claims.ram_gib) : "",
    storage: snapshot.claims?.storage_capacity_gb !== undefined ? String(snapshot.claims.storage_capacity_gb) : "",
    cpu: String(snapshot.claims?.cpu_model ?? snapshot.claims?.cpu ?? ""),
    gpu: String(snapshot.claims?.gpu_model ?? ""),
    display: String(snapshot.claims?.display_resolution ?? ""),
    askingPrice: rawPrice !== undefined ? String(rawPrice) : "",
    listingUrl: String(snapshot.claims?.listing_url ?? ""),
    notes,
  };
}

function toClaims(fields: ClaimFields): Claims {
  const claims: Claims = {};
  if (fields.model.trim()) claims.model = fields.model.trim();
  if (Number(fields.ram) > 0) claims.ram_gib = Number(fields.ram);
  if (Number(fields.storage) > 0) claims.storage_capacity_gb = Number(fields.storage);
  if (fields.cpu.trim()) claims.cpu_model = fields.cpu.trim();
  if (fields.gpu.trim()) claims.gpu_model = fields.gpu.trim();
  if (fields.display.trim()) claims.display_resolution = fields.display.trim();
  if (Number(fields.askingPrice) > 0) claims.asking_price = Number(fields.askingPrice);
  if (fields.listingUrl.trim()) claims.listing_url = fields.listingUrl.trim();
  return claims;
}

const riskTitles: Record<string, string> = {
  critical: "Stop: critical hardware fault",
  high_risk: "High risk — verify before buying",
  review: "Review these findings before buying",
  no_detected_anomaly_in_evaluated_checks: "No anomaly found in completed checks",
  insufficient_data: "Not enough evidence for a verdict",
};

export function Diagnostics() {
  const { session, lens } = useXflash();
  const expert = lens === "expert";
  return (
    <main className="x-main" id="main-content">
      <PageHeader
        eyebrow={expert ? "Expert telemetry workbench" : "Buyer assurance workflow"}
        title={expert ? "Inspection console" : "Check before you pay"}
        description={
          expert
            ? "Collect a live snapshot or import a JSON snapshot, inspect rule coverage, and drill into raw hardware registers."
            : "Know what you’re buying. Compare the seller’s listing against real hardware measurements and check condition in person."
        }
        actions={
          session ? (
            <Link to="/$section" params={{ section: "certificate" }} className="x-btn">
              <Printer />
              {expert ? "Technical report" : "Print inspection record"}
            </Link>
          ) : undefined
        }
      />
      <EngineNotice />
      {!expert && <BuyerProgress session={session} />}
      {!expert && session ? (
        <>
          <SessionResults session={session} />
          <details className="x-buyer-reinspect">
            <summary>Listing details & new inspection</summary>
            <InspectionSetup />
          </details>
        </>
      ) : (
        <div className="x-dashboard-grid">
          <InspectionSetup />
          <div className="x-results-column">
            {session ? (
              <SessionResults session={session} />
            ) : expert ? (
              <Panel>
                <EmptyState
                  title="No session loaded"
                  description="Run a live collection on this machine or import an exported snapshot JSON to evaluate rules and inspect raw telemetry."
                />
              </Panel>
            ) : (
              <BuyerReadiness />
            )}
          </div>
        </div>
      )}
    </main>
  );
}

function InspectionSetup() {
  const { busy, probe, inspectLive, importSnapshot, probed, session, lens } = useXflash();
  const expert = lens === "expert";
  const [fields, setFields] = useState<ClaimFields>(() =>
    fieldsFromSnapshot(
      session ? { ...session.snapshot, claims: session.snapshot.claims ?? session.claims ?? {} } : null,
      session?.operator_notes ?? "",
    ),
  );
  const [listingText, setListingText] = useState("");
  const [parsingListing, setParsingListing] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const { inspectionAuthorized: authorized, setInspectionAuthorized: setAuthorized } = useXflash();

  useEffect(() => {
    if (session) {
      setFields(
        fieldsFromSnapshot(
          { ...session.snapshot, claims: session.snapshot.claims ?? session.claims ?? {} },
          session.operator_notes ?? "",
        ),
      );
    }
  }, [session?.id]);

  const set = (key: keyof ClaimFields, value: string) => setFields((current) => ({ ...current, [key]: value }));

  const extractListing = async () => {
    if (!listingText.trim()) {
      toast.error("Paste the seller’s listing text first.");
      return;
    }
    setParsingListing(true);
    setErrorMessage("");
    try {
      const { claims } = await xflashApi.parseListing(listingText);
      setFields((current) => ({
        ...current,
        ...(claims.model ? { model: claims.model } : {}),
        ...(claims.ram_gib !== undefined ? { ram: String(claims.ram_gib) } : {}),
        ...(claims.storage_gb !== undefined ? { storage: String(claims.storage_gb) } : {}),
        ...(claims.cpu_model ? { cpu: claims.cpu_model } : {}),
        ...(claims.gpu_model ? { gpu: claims.gpu_model } : {}),
        ...(claims.display_resolution ? { display: claims.display_resolution } : {}),
        ...(claims.asking_price !== undefined ? { askingPrice: String(claims.asking_price) } : {}),
      }));
      toast.success("Listing specs extracted offline. Review before running the check.");
    } catch (error) {
      const msg = error instanceof Error ? error.message : "Could not extract listing claims.";
      setErrorMessage(msg);
      toast.error(msg);
    } finally {
      setParsingListing(false);
    }
  };

  const detect = async () => {
    setErrorMessage("");
    try {
      await probe();
      toast.success("Hardware detected. Seller claims were kept unchanged.");
    } catch (error) {
      const msg = error instanceof Error ? error.message : "Hardware detection failed.";
      setErrorMessage(msg);
      toast.error(msg);
    }
  };

  const runLive = async () => {
    setErrorMessage("");
    try {
      const result = await inspectLive(toClaims(fields), fields.notes.trim());
      toast.success(`Inspection ${result.id} completed and saved locally.`);
    } catch (error) {
      const msg = error instanceof Error ? error.message : "Live inspection failed.";
      setErrorMessage(msg);
      toast.error(msg);
    }
  };

  const upload = async (file?: File) => {
    if (!file) return;
    setErrorMessage("");
    try {
      const parsed = JSON.parse(await file.text()) as unknown;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("The snapshot must be a JSON object.");
      }
      const snap = parsed as Snapshot;
      const mergedClaims = { ...(snap.claims ?? {}), ...toClaims(fields) };
      if (Object.keys(mergedClaims).length > 0) snap.claims = mergedClaims;
      const result = await importSnapshot(snap, fields.notes.trim() || `Imported ${file.name}`);
      toast.success(`Snapshot ${result.id} analyzed and saved locally.`);
    } catch (error) {
      const msg = error instanceof Error ? error.message : "Could not import this snapshot.";
      setErrorMessage(msg);
      toast.error(msg);
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (authorized && busy === null) void runLive();
  };

  const probedRam = computeMemoryGib(probed?.memory);
  const probedStorage = computeStorageTotalGb(probed?.storage);

  return (
    <Panel
      title={expert ? "Collection & claims" : "What the seller claims"}
      description={
        expert
          ? "Optional seller claims trigger RAM and storage capacity mismatch rules."
          : "Optional. Paste the listing text or enter what the seller promised—leave blank anything unstated."
      }
      className="x-setup-panel"
    >
      {!expert && (
        <details className="x-listing-box" open>
          <summary>Paste marketplace listing (offline parser)</summary>
          <div className="x-listing-box-body">
            <textarea
              id="listingPasteInputMain"
              rows={2}
              className="x-filter-input"
              value={listingText}
              onChange={(e) => setListingText(e.target.value)}
              placeholder="e.g. ThinkPad T14 Gen 2 i7-1165G7 16GB RAM 512GB SSD $450"
            />
            <XButton
              id="extractSpecsBtnMain"
              type="button"
              className="x-btn"
              disabled={parsingListing || busy !== null}
              onClick={() => void extractListing()}
            >
              {parsingListing ? <LoaderCircle className="animate-spin" /> : <Sparkles />}
              {parsingListing ? "Extracting…" : "Extract specs offline"}
            </XButton>
          </div>
        </details>
      )}

      <XButton id="setupProbeBtn" className="x-btn x-btn-block" onClick={() => void detect()} disabled={busy !== null}>
        {busy === "probe" ? <LoaderCircle className="animate-spin" /> : <ScanLine />}
        {busy === "probe" ? "Reading hardware…" : "Auto-detect specs"}
      </XButton>

      <form className="x-form" onSubmit={submit}>
        <label className="x-consent">
          <input type="checkbox" checked={authorized} onChange={(event) => setAuthorized(event.target.checked)} />
          I own this laptop or am authorized to inspect it with read-only hardware collection.
        </label>
        <p className="x-form-note">No disk writes, repairs, firmware changes, or stress tests are part of this collection. Longer tests require separate consent.</p>
        <label>
          Listing model
          <input
            id="claimModel"
            value={fields.model}
            onChange={(e) => set("model", e.target.value)}
            placeholder="e.g. ThinkPad T14 Gen 2"
            autoComplete="off"
          />
        </label>
        <div className="x-form-row">
          <label>
            RAM (GiB)
            <input id="claimRam" type="number" min="1" step="1" value={fields.ram} onChange={(e) => set("ram", e.target.value)} placeholder="16" />
          </label>
          <label>
            Storage (GB)
            <input
              id="claimStorage"
              type="number"
              min="1"
              step="1"
              value={fields.storage}
              onChange={(e) => set("storage", e.target.value)}
              placeholder="512"
            />
          </label>
        </div>
        <label>
          Asking price (USD, optional)
          <input
            id="claimPrice"
            type="number"
            min="1"
            step="1"
            value={fields.askingPrice}
            onChange={(e) => set("askingPrice", e.target.value)}
            placeholder="e.g. 450"
          />
        </label>
        <details className="x-claim-details" open={expert}>
          <summary>Processor, graphics, screen & listing reference</summary>
          <label>
            CPU specification
            <input id="claimCpu" value={fields.cpu} onChange={(e) => set("cpu", e.target.value)} placeholder="Intel Core i7…" autoComplete="off" />
          </label>
          <label>
            GPU / graphics
            <input id="claimGpu" value={fields.gpu} onChange={(e) => set("gpu", e.target.value)} placeholder="Intel Iris Xe…" autoComplete="off" />
          </label>
          <label>
            Display resolution
            <input
              id="claimDisplay"
              value={fields.display}
              onChange={(e) => set("display", e.target.value)}
              placeholder="1920x1080"
              autoComplete="off"
            />
          </label>
          <label>
            Marketplace reference (stored locally only)
            <input
              id="claimUrl"
              value={fields.listingUrl}
              onChange={(e) => set("listingUrl", e.target.value)}
              placeholder="Local memo or listing link"
              autoComplete="off"
            />
          </label>
        </details>
        <label>
          Inspection notes
          <textarea
            id="operatorNotes"
            rows={2}
            value={fields.notes}
            onChange={(e) => set("notes", e.target.value)}
            placeholder="Inspected in person"
          />
        </label>
        <XButton id="runLiveBtn" type="submit" className="x-btn x-btn-p x-btn-block" disabled={busy !== null || !authorized}>
          {busy === "live" ? <LoaderCircle className="animate-spin" /> : <Play />}
          {busy === "live" ? "Checking…" : expert ? "Run live collection" : "Check this laptop"}
        </XButton>
        <div className="x-button-row">
          <XButton id="importSnapshotBtn" type="button" className="x-btn x-btn-block" onClick={() => fileRef.current?.click()} disabled={busy !== null}>
            <Upload />
            Import snapshot JSON
          </XButton>
        </div>
        <input
          ref={fileRef}
          id="snapshotFileInput"
          className="hidden"
          type="file"
          accept=".json,application/json"
          aria-label="Upload JSON hardware snapshot"
          onChange={(e) => void upload(e.target.files?.[0])}
        />
      </form>
      {probed && (
        <div id="probedSpecsBox" className="x-detected-specs">
          <strong>Detected hardware — not seller claims</strong>
          <DataRows
            data={{
              model: probed.system?.["model"],
              cpu: probed.cpu?.["model"],
              memory_gib: probedRam !== undefined ? `${probedRam.toFixed(1)} GiB` : undefined,
              storage_gb: probedStorage !== undefined ? `${Math.round(probedStorage)} GB` : undefined,
              display: probed.display?.["resolution"],
            }}
          />
        </div>
      )}
      {errorMessage && (
        <p className="x-inline-error" role="alert">
          {errorMessage}
        </p>
      )}
    </Panel>
  );
}

function SessionResults({ session }: { session: Session }) {
  const { savePortable, lens, health: engineHealth } = useXflash();
  const expert = lens === "expert";
  const [saving, setSaving] = useState(false);
  const [savedPath, setSavedPath] = useState("");
  const [copiedCmd, setCopiedCmd] = useState(false);
  const copyTimer = useRef<number | null>(null);
  useEffect(() => () => { if (copyTimer.current) window.clearTimeout(copyTimer.current); }, []);
  const battery = session.snapshot.battery;
  const health = computeBatteryHealth(battery);
  const drive = session.snapshot.storage?.devices?.[0];
  const wear = drive?.nvme_percentage_used;
  const thermals = normalizeThermals(session.snapshot.thermals);
  const risk = session.report.risk_state ?? session.risk_state ?? "insufficient_data";
  const synthetic = isSyntheticSession(session);

  const save = async () => {
    setSaving(true);
    try {
      const result = await savePortable();
      setSavedPath(`${result.html_file} (${result.directory})`);
      toast.success(`Saved ${result.html_file} and ${result.json_file} to ${result.directory}.`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save the report.");
    } finally {
      setSaving(false);
    }
  };

  const copyTuiResume = async () => {
    const portableFlag = engineHealth?.portable_mode ? " --portable" : "";
    const cmd = `xflash tui${portableFlag} --session ${session.id}`;
    try {
      await navigator.clipboard.writeText(cmd);
      setCopiedCmd(true);
      if (copyTimer.current) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopiedCmd(false), 2000);
      toast.success(`Copied terminal command: ${cmd}`);
    } catch {
      toast.info(`Run in terminal: ${cmd}`);
    }
  };

  const batteryTone: "pass" | "warn" | "crit" = health === undefined ? "pass" : health < 60 ? "crit" : health < 80 ? "warn" : "pass";
  const wearTone: "pass" | "warn" | "crit" = wear === undefined ? "pass" : wear >= 95 ? "crit" : wear >= 80 ? "warn" : "pass";
  const tempTone: "pass" | "warn" | "crit" =
    thermals.cpuTempC === undefined ? "pass" : thermals.cpuTempC >= 95 ? "crit" : thermals.cpuTempC >= 80 ? "warn" : "pass";

  return (
    <div id="sessionResults" className="x-session-results">
      <section id="verdictBanner" className={`x-verdict ${risk}`}>
        <div className="x-verdict-top">
          <div>
            <div className="x-verdict-badges">
              <StatusBadge status={risk}>
                {expert
                  ? undefined
                  : risk === "critical"
                    ? "Critical fault"
                    : risk === "high_risk"
                      ? "High risk"
                      : risk === "review"
                        ? "Review findings"
                        : risk === "no_detected_anomaly_in_evaluated_checks"
                          ? "Completed checks only"
                          : "Insufficient telemetry"}
              </StatusBadge>
              {synthetic && <span className="x-status none">Synthetic JSON fixture — not live hardware</span>}
            </div>
            <h2>{riskTitles[risk] ?? "Inspection complete"}</h2>
            <p>
              {expert
                ? `${session.report.finding_count ?? 0} findings · risk_state=${risk} · generator=${session.report.generated_by ?? "unknown"}`
                : risk === "insufficient_data"
                  ? "Too few measurements are available. Do not interpret missing evidence as healthy hardware."
                  : "This is hardware evidence, not a purchase guarantee. Review flagged concerns, missing measurements, and physical condition."}
            </p>
          </div>
          <div className="x-session-meta">
            <strong>{session.system_model || String(session.snapshot.system?.["model"] ?? "") || "Unknown model"}</strong>
            {expert && <span className="x-mono-sm">{session.id}</span>}
            <span>{session.created_at ? new Date(session.created_at).toLocaleString() : "Just now"}</span>
          </div>
        </div>
        <div className="x-gauge-grid">
          <Gauge
            value={health ?? 0}
            unavailable={health === undefined}
            tone={batteryTone}
            label="Battery capacity"
            detail={battery?.cycle_count != null ? `${battery.cycle_count} reported cycles` : "Cycle count unavailable"}
          />
          <Gauge
            value={wear ?? 0}
            unavailable={wear === undefined}
            tone={wearTone}
            label="NVMe endurance used"
            detail={drive ? `${mediaErrorSummary(drive.media_errors)} · ${drive.protocol ?? "drive"}` : "No storage device data"}
          />
          {expert && (
            <Gauge
              value={thermals.cpuTempC ?? 0}
              unavailable={thermals.cpuTempC === undefined}
              tone={tempTone}
              displayValue={thermals.cpuTempC !== undefined ? `${thermals.cpuTempC.toFixed(0)}°C` : "—"}
              label="CPU thermal sensor"
              detail={thermals.zones.length ? `${thermals.zones.length} thermal zone(s)` : "Thermal sensor unavailable"}
            />
          )}
        </div>
        <div className="x-export-bar">
          <a className="x-btn" href={exportUrl(session.id, "html")} target="_blank" rel="noreferrer">
            <Download />
            {expert ? "HTML" : "Report"}
          </a>
          {expert && (
            <a className="x-btn" href={exportUrl(session.id, "json")} target="_blank" rel="noreferrer">
              <Download />
              JSON
            </a>
          )}
          <Link to="/$section" params={{ section: "certificate" }} className="x-btn">
            <Printer />
            Print
          </Link>
          <XButton id="saveUsbReportBtn" className="x-btn x-btn-p" onClick={() => void save()} disabled={saving}>
            {saving ? <LoaderCircle className="animate-spin" /> : <Usb />}
            {saving ? "Saving…" : "Save to reports"}
          </XButton>
          {expert && (
            <XButton id="copyTuiResumeBtn" className="x-btn" onClick={() => void copyTuiResume()} title={`xflash tui --session ${session.id}`}>
              {copiedCmd ? <Check /> : <Terminal />}
              {copiedCmd ? "Copied command" : "Resume in TUI"}
            </XButton>
          )}
        </div>
        {savedPath && (
          <p id="saveUsbReportStatus" className="x-form-note" role="status">
            Saved report: {savedPath}
          </p>
        )}
      </section>
      {expert ? (
        <ResultTabs session={session} />
      ) : (
        <>
          <BuyerReview session={session} onReviewChecks={() => document.getElementById("buyer-physical-checks")?.focus()} />
          <Panel title="Concerns to discuss with the seller">
            <FindingsList session={session} />
          </Panel>
          <Panel title="Listing vs. measured hardware">
            <ClaimsComparison session={session} />
          </Panel>
          <details className="x-buyer-coverage">
            <summary>Checks with missing or incomplete evidence</summary>
            <Coverage session={session} />
          </details>
          <section id="buyer-physical-checks" className="x-panel" tabIndex={-1}>
            <h2>In-person condition checks</h2>
            <p className="x-section-intro">Recorded outcomes stay with this inspection. A failed or excluded check is not a pass.</p>
            <ManualChecklist session={session} />
          </section>
        </>
      )}
    </div>
  );
}

type ResultTab = "findings" | "comparison" | "coverage" | "manual" | "telemetry";

function ResultTabs({ session }: { session: Session }) {
  const tabs: readonly ResultTab[] = ["findings", "comparison", "coverage", "manual", "telemetry"];
  const names: Record<ResultTab, string> = {
    findings: "Findings",
    comparison: "Claims diff",
    coverage: "Coverage",
    manual: "Manual",
    telemetry: "Telemetry",
  };
  const [active, setActive] = useState<ResultTab>("findings");
  const selected = tabs.includes(active) ? active : "findings";
  return (
    <Panel className="x-result-tabs">
      <div className="x-tabs" role="tablist" aria-label="Inspection result views">
        {tabs.map((tab, index) => (
          <XButton
            key={tab}
            id={`result-tab-${tab}`}
            role="tab"
            aria-controls="result-panel"
            aria-selected={selected === tab}
            tabIndex={selected === tab ? 0 : -1}
            onKeyDown={(event) => {
              let target: ResultTab | undefined;
              if (event.key === "ArrowRight") target = tabs[(index + 1) % tabs.length];
              if (event.key === "ArrowLeft") target = tabs[(index - 1 + tabs.length) % tabs.length];
              if (event.key === "Home") target = tabs[0];
              if (event.key === "End") target = tabs.at(-1);
              if (target) {
                event.preventDefault();
                setActive(target);
                document.getElementById(`result-tab-${target}`)?.focus();
              }
            }}
            onClick={() => setActive(tab)}
          >
            {names[tab]}
          </XButton>
        ))}
      </div>
      <div id="result-panel" role="tabpanel" aria-labelledby={`result-tab-${selected}`} tabIndex={0}>
        {selected === "findings" && <FindingsList session={session} />}
        {selected === "comparison" && <ClaimsComparison session={session} />}
        {selected === "coverage" && <Coverage session={session} />}
        {selected === "manual" && <ManualChecklist session={session} />}
        {selected === "telemetry" && <ExpertTelemetry session={session} />}
      </div>
    </Panel>
  );
}

export function FindingsList({ session, emptyTitle = "No automatic findings recorded", emptyDescription = "No rule-based findings are recorded for this view. Review coverage and incomplete evidence; physical checks are still needed." }: { session: Session; emptyTitle?: string; emptyDescription?: string }) {
  const findings = sessionFindings(session);
  if (!findings.length) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }
  return (
    <div className="x-findings-list">
      {findings.map((finding, index) => (
        <FindingCard key={`${finding.code}-${index}`} finding={finding} />
      ))}
    </div>
  );
}

export function ClaimsComparison({ session }: { session: Session }) {
  const snap = session.snapshot;
  const claims = snap.claims ?? session.claims ?? {};
  const driveCount = snap.storage?.devices?.length ?? 0;
  const observedRam = computeMemoryGib(snap.memory);
  const observedStorage = computeStorageTotalGb(snap.storage);
  const rows = [
    { spec: "System model", claim: claims.model, observed: snap.system?.["model"], status: claims.model ? "Verify match manually" : "Not claimed" },
    {
      spec: "RAM",
      claim: claims.ram_gib ? `${claims.ram_gib} GiB` : undefined,
      observed: observedRam !== undefined ? `${observedRam.toFixed(1)} GiB` : undefined,
      status: session.report.coverage?.["memory_capacity_claim"],
    },
    {
      spec: "Storage",
      claim: claims.storage_capacity_gb ? `${claims.storage_capacity_gb} GB` : undefined,
      observed: observedStorage !== undefined ? `${observedStorage.toFixed(1)} GB (${driveCount} drive${driveCount === 1 ? "" : "s"})` : undefined,
      status: session.report.coverage?.["storage_capacity_claim"],
    },
    { spec: "CPU", claim: claims.cpu_model ?? claims.cpu, observed: snap.cpu?.["model"], status: (claims.cpu_model ?? claims.cpu) ? "Verify match manually" : "Not claimed" },
    { spec: "GPU", claim: claims.gpu_model, observed: snap.gpu?.["model"], status: claims.gpu_model ? "Verify match manually" : "Not claimed" },
    {
      spec: "Display",
      claim: claims.display_resolution,
      observed: snap.display?.["resolution"],
      status: claims.display_resolution ? "Verify match manually" : "Not claimed",
    },
  ];
  return (
    <div className="x-table-wrap">
      <table className="x-table">
        <thead>
          <tr>
            <th>Specification</th>
            <th>Listing claim</th>
            <th>Observed</th>
            <th>Assessment</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.spec}>
              <td>{row.spec}</td>
              <td>{formatValue(row.claim)}</td>
              <td>{formatValue(row.observed)}</td>
              <td>
                {typeof row.status === "string" &&
                ["passed", "warning", "high", "critical", "inconclusive", "skipped"].includes(row.status) ? (
                  <StatusBadge status={row.status} />
                ) : (
                  <span className="x-muted">{row.status ?? "Not evaluated"}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Coverage({ session }: { session: Session }) {
  const coverage = session.report.coverage ?? session.coverage ?? {};
  return (
    <div>
      <p className="x-section-intro">Skipped, unavailable, and untested checks remain distinct from a pass.</p>
      <div className="x-table-wrap">
        <table className="x-table">
          <thead>
            <tr>
              <th>Check</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(coverage).map(([check, status]) => (
              <tr key={check}>
                <td>
                  <code>{check}</code>
                </td>
                <td>
                  <StatusBadge status={status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ManualChecklist({ session }: { session: Session }) {
  const { recordManual } = useXflash();
  const [saving, setSaving] = useState<string | null>(null);
  const update = async (name: string, status: string, notes: string) => {
    setSaving(name);
    try {
      await recordManual(name, status, notes);
      toast.success("Physical check saved to this inspection.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save the physical check.");
    } finally {
      setSaving(null);
    }
  };
  return (
    <div className="x-checklist">
      {physicalChecks.map(({ id, title, description, section }) => {
        const current = session.manual_checks?.[id] ?? { status: "not_tested", notes: "" };
        return (
          <ManualItem
            key={`${session.id}-${id}-${current.checked_at ?? "new"}`}
            id={id}
            section={section}
            title={title}
            description={description}
            status={current.status}
            notes={current.notes ?? ""}
            saving={saving !== null}
            onSave={update}
          />
        );
      })}
    </div>
  );
}

function ManualItem({
  id,
  section,
  title,
  description,
  status,
  notes,
  saving,
  onSave,
}: {
  id: string;
  section: string;
  title: string;
  description: string;
  status: string;
  notes: string;
  saving: boolean;
  onSave: (id: string, status: string, notes: string) => Promise<void>;
}) {
  const noteRef = useRef<HTMLInputElement>(null);
  return (
    <article className="x-check-item">
      <div className="x-check-head">
        <div>
          <h3>{title}</h3>
          <p>{description}</p>
        </div>
        <StatusBadge status={status} />
      </div>
      <div className="x-check-actions">
        <Link className="x-btn" to="/$section" params={{ section }}>
          Open test
        </Link>
        {["passed", "failed", "not_applicable"].map((value) => (
          <XButton
            key={value}
            className={`x-btn ${status === value ? "x-selected" : ""}`}
            disabled={saving}
            onClick={() => void onSave(id, value, noteRef.current?.value ?? "")}
          >
            {labelize(value)}
          </XButton>
        ))}
      </div>
      <div className="x-check-note">
        <input ref={noteRef} defaultValue={notes} aria-label={`Notes for ${title}`} placeholder="Optional notes" />
        <XButton
          className="x-btn x-icon-btn"
          disabled={saving}
          aria-label={`Save notes for ${title}`}
          title="Save notes"
          onClick={() => void onSave(id, status, noteRef.current?.value ?? "")}
        >
          <Save />
        </XButton>
      </div>
    </article>
  );
}

function ExpertTelemetry({ session }: { session: Session }) {
  const [filter, setFilter] = useState("");
  const [group, setGroup] = useState<"all" | "system" | "cpu" | "storage" | "battery">("all");
  const snap = session.snapshot;
  const thermals = normalizeThermals(snap.thermals);
  const query = filter.trim().toLowerCase();

  const filterObj = (obj: Record<string, unknown>) =>
    !query
      ? obj
      : Object.fromEntries(
          Object.entries(obj).filter(([k, v]) => `${k} ${JSON.stringify(v)}`.toLowerCase().includes(query)),
        );

  return (
    <div id="expertTelemetryWorkbench">
      <div className="x-button-row">
        <input
          className="x-filter-input max-w-sm"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter telemetry registers…"
          aria-label="Filter telemetry registers"
        />
        {(
          [
            ["all", "All"],
            ["system", "System & OS"],
            ["cpu", "CPU & Thermal"],
            ["storage", "Storage SMART"],
            ["battery", "Battery & Power"],
          ] as const
        ).map(([key, label]) => (
          <XButton key={key} className={`x-btn ${group === key ? "x-selected" : ""}`} onClick={() => setGroup(key)}>
            {label}
          </XButton>
        ))}
      </div>

      <div className="x-telemetry-grid">
        {(group === "all" || group === "system") && (
          <>
            <Panel title="System & DMI firmware">
              <DataRows data={filterObj(snap.system ?? {})} />
            </Panel>
            <Panel title="Extended OS & boot">
              <DataRows data={filterObj(snap.system_extended ?? {})} />
            </Panel>
            <Panel title="Display & GPU">
              <DataRows data={filterObj({ ...(snap.gpu ?? {}), ...(snap.display ?? {}) })} />
            </Panel>
            <Panel title="Memory">
              <DataRows data={filterObj((snap.memory ?? {}) as Record<string, unknown>)} />
            </Panel>
          </>
        )}

        {(group === "all" || group === "cpu") && (
          <>
            <Panel title="CPU topology">
              <DataRows data={filterObj(snap.cpu ?? {})} />
            </Panel>
            <Panel title="Thermal zones">
              <DataRows
                data={filterObj({
                  cpu_temp_c: thermals.cpuTempC,
                  max_temp_c: thermals.maxTempC,
                  average_temp_c: thermals.averageTempC,
                  zones: thermals.zones.map((z) => `${z.type}: ${z.temp_c}°C`),
                })}
              />
            </Panel>
          </>
        )}

        {(group === "all" || group === "battery") && (
          <>
            <Panel title="Battery controller">
              <DataRows data={filterObj((snap.battery ?? {}) as Record<string, unknown>)} />
            </Panel>
            <Panel title="AC adapter">
              <DataRows data={filterObj((snap.ac_adapter ?? {}) as Record<string, unknown>)} />
            </Panel>
          </>
        )}

        {(group === "all" || group === "storage") && (
          <Panel title="Storage SMART & NVMe registers" className="x-span-full">
            {(snap.storage?.devices ?? []).length === 0 ? (
              <p className="x-muted">No storage device records available.</p>
            ) : (
              (snap.storage?.devices ?? []).map((drive, idx) => {
                const decoded = decodeNvmeCriticalWarning(drive.nvme_critical_warning);
                return (
                  <div key={idx} className="mb-4 border-b border-x-line pb-4 last:border-b-0">
                    <strong className="text-sm">{drive.model ?? `Drive ${idx + 1}`}</strong>
                    <DataRows
                      data={filterObj({
                        ...drive,
                        nvme_critical_warning_decoded: decoded.length ? decoded.join(", ") : "0 (none)",
                      })}
                    />
                  </div>
                );
              })
            )}
          </Panel>
        )}

        <div className="x-span-full">
          <RawData data={snap} label="Complete snapshot JSON" />
          <RawData data={session.report} label="Complete analysis report JSON" />
        </div>
      </div>
    </div>
  );
}
