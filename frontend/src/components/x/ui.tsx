import { XButton } from "@/components/x/Button";
import { useState, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { AlertCircle, ArrowLeft, ArrowRight, ChevronDown, LoaderCircle, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { physicalChecks, type PhysicalCheckId } from "@/lib/buyer-evidence";
import { buyerImpactText } from "@/lib/inspection-evidence";
import { getApiBase, validateApiBase, type Finding, type Session } from "@/lib/xflash-api";
import { useXflash } from "@/lib/xflash";

export const labelize = (value: string) => value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export function StatusBadge({ status, children }: { status?: string | undefined; children?: ReactNode }) {
  const value = status ?? "none";
  const tone = [
    "passed",
    "pass",
    "healthy",
    "connected",
    "clean",
    "completed_without_error",
    "success",
    "no_detected_anomaly_in_evaluated_checks",
  ].includes(value)
    ? "pass"
    : ["critical", "high", "high_risk", "failed", "failure", "failing"].includes(value)
      ? "crit"
      : ["warning", "review"].includes(value)
        ? "wn"
        : "none";
  return <span className={`x-status ${tone}`}>{children ?? labelize(value)}</span>;
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <div className="x-page-head">
      <div>
        {eyebrow && <div className="x-eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {actions && <div className="x-page-actions">{actions}</div>}
    </div>
  );
}

export function Panel({
  title,
  description,
  action,
  children,
  className = "",
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`x-panel ${className}`}>
      {(title || action) && (
        <header className="x-panel-head">
          <div>
            {title && <h2>{title}</h2>}
            {description && <p>{description}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function EmptyState({ title, description, children }: { title: string; description: string; children?: ReactNode }) {
  return (
    <div className="x-empty">
      <ShieldCheck aria-hidden="true" />
      <h2>{title}</h2>
      <p>{description}</p>
      {children && <div className="x-empty-actions">{children}</div>}
    </div>
  );
}

export function SessionRequired({ area }: { area: string }) {
  return (
    <EmptyState
      title={`No inspection data for ${area}`}
      description="Run a live inspection or import a saved snapshot JSON first. Missing data is never shown as a pass."
    >
      <Link to="/" className="x-btn x-btn-p">
        Open inspection setup
      </Link>
    </EmptyState>
  );
}

export function EngineNotice() {
  const { engineState, health, refreshHealth } = useXflash();
  const [retrying, setRetrying] = useState(false);
  const [address, setAddress] = useState(() => "");
  const [connectionError, setConnectionError] = useState("");
  if (engineState === "connected") return null;
  return (
    <div className="x-notice" role="status">
      <AlertCircle aria-hidden="true" />
      <div>
        <strong>{engineState === "checking" ? "Looking for the local Xflash engine…" : "Local engine not connected"}</strong>
        <p>
          {engineState === "checking"
            ? "Hardware actions will become available when the local service responds."
            : "Start the local Xflash engine on the laptop being inspected. No hardware scan has run."}
        </p>
        {health?.portable_mode && <p>Portable mode saves Xflash data in the selected folder.</p>}
        {engineState === "disconnected" && (
          <details
            className="x-engine-settings"
            onToggle={(event) => {
              if (event.currentTarget.open) setAddress(getApiBase());
            }}
          >
            <summary>Engine address</summary>
            <form
              className="x-engine-address"
              onSubmit={async (event) => {
                event.preventDefault();
                setConnectionError("");
                try {
                  const next = validateApiBase(address);
                  window.localStorage.setItem("xflash-api-base", next);
                  setRetrying(true);
                  if (!(await refreshHealth())) {
                    setConnectionError("No engine responded at this address. Check that Xflash is running locally.");
                  }
                } catch (error) {
                  setConnectionError(error instanceof Error ? error.message : "Could not connect.");
                } finally {
                  setRetrying(false);
                }
              }}
            >
              <label>
                Local Xflash address
                <input
                  type="text"
                  value={address}
                  onChange={(event) => setAddress(event.target.value)}
                  placeholder="http://127.0.0.1:8080"
                />
              </label>
              <XButton type="submit" className="x-btn" disabled={retrying}>
                {retrying && <LoaderCircle className="animate-spin" />}
                Connect
              </XButton>
            </form>
            <p>Leave blank for the same address as this website. Scans run on the engine’s computer.</p>
            {connectionError && (
              <p className="x-inline-error" role="alert">
                {connectionError}
              </p>
            )}
          </details>
        )}
      </div>
      {engineState === "disconnected" && (
        <XButton
          className="x-btn"
          disabled={retrying}
          onClick={async () => {
            setRetrying(true);
            await refreshHealth();
            setRetrying(false);
          }}
        >
          {retrying && <LoaderCircle className="animate-spin" />}Retry connection
        </XButton>
      )}
    </div>
  );
}

export function Gauge({
  value,
  label,
  detail,
  unavailable = false,
  tone = "pass",
  displayValue,
}: {
  value: number;
  label: string;
  detail: string;
  unavailable?: boolean;
  tone?: "pass" | "warn" | "crit";
  displayValue?: string;
}) {
  const safe = Math.max(0, Math.min(100, value));
  const shown = unavailable ? "—" : displayValue ?? `${Math.round(safe)}%`;
  return (
    <div className={`x-gauge ${unavailable ? "" : tone}`}>
      <svg viewBox="0 0 42 42" role="img" aria-label={unavailable ? `${label}: unavailable` : `${label}: ${shown}`}>
        <circle className="x-gauge-track" cx="21" cy="21" r="15.9155" pathLength={100} />
        <circle
          className="x-gauge-val"
          cx="21"
          cy="21"
          r="15.9155"
          pathLength={100}
          style={{ "--p": unavailable ? 0 : safe } as React.CSSProperties}
        />
        <text x="21" y="23" textAnchor="middle">
          {shown}
        </text>
      </svg>
      <div>
        <strong>{label}</strong>
        <span>{detail}</span>
      </div>
    </div>
  );
}

export function FindingCard({ finding, defaultOpen = false }: { finding: Finding; defaultOpen?: boolean }) {
  const { lens } = useXflash();
  const expert = lens === "expert";
  const [open, setOpen] = useState(defaultOpen);
  return (
    <article className={`x-finding ${finding.severity}`}>
      <div className="x-finding-top">
        <StatusBadge status={finding.severity} />
        {expert && <code>{finding.code}</code>}
        {expert && <span className="x-muted x-mono-sm">{finding.component}</span>}
        {expert && finding.confidence && <span className="x-muted x-mono-sm">confidence {String(finding.confidence)}</span>}
      </div>
      <h3>{finding.title}</h3>
      <div className="x-finding-grid">
        <div>
          <strong>{expert ? "Observed telemetry" : "What was found"}</strong>
          <p>{finding.details}</p>
        </div>
        {!expert && (
          <div>
            <strong>Why it matters</strong>
            <p>{buyerImpactText(finding)}</p>
          </div>
        )}
        <div>
          <strong>What to do next</strong>
          <p>{finding.recommended_action || "Review the evidence and repeat the check with a supported interface."}</p>
        </div>
      </div>
      {expert && (
        <XButton className="x-evidence-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          Evidence & source <ChevronDown className={open ? "rotate-180" : ""} />
        </XButton>
      )}
      {expert && open && (
        <pre className="x-code">
          {JSON.stringify(
            {
              evidence: finding.evidence ?? {},
              confidence: finding.confidence ?? "unknown",
              source: finding.source ?? "not recorded",
            },
            null,
            2,
          )}
        </pre>
      )}
    </article>
  );
}

export function QuickCheckRecorder({ checkId }: { checkId: PhysicalCheckId }) {
  const { session, recordManual } = useXflash();
  const [saving, setSaving] = useState(false);
  const meta = physicalChecks.find((c) => c.id === checkId);
  if (!meta) return null;
  const current = session?.manual_checks?.[checkId]?.status ?? "not_tested";

  const save = async (status: string) => {
    if (!session) {
      toast.error("Run or load an inspection first to save physical check results.");
      return;
    }
    setSaving(true);
    try {
      await recordManual(checkId, status);
      toast.success(`${meta.title} marked ${labelize(status)}.`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save physical check.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="x-quick-record">
      <div>
        <strong>Record outcome: {meta.title}</strong>
        <span>{session ? meta.description : "Run an inspection on Diagnostics first to save this outcome with the session."}</span>
      </div>
      <div className="x-check-actions">
        <StatusBadge status={current} />
        {(["passed", "failed", "not_applicable"] as const).map((status) => (
          <XButton
            key={status}
            className={`x-btn ${current === status ? "x-selected" : ""}`}
            disabled={saving || !session}
            onClick={() => void save(status)}
          >
            {labelize(status)}
          </XButton>
        ))}
      </div>
    </div>
  );
}

export function DataRows({ data }: { data: Record<string, unknown> }) {
  const entries = Object.entries(data);
  if (!entries.length) return <p className="x-muted">No data was returned for this check.</p>;
  return (
    <dl className="x-data-rows">
      {entries.map(([key, value]) => (
        <div key={key}>
          <dt>{labelize(key)}</dt>
          <dd>{formatValue(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Not available";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function RawData({ data, label = "Raw response" }: { data: unknown; label?: string }) {
  return (
    <details className="x-raw">
      <summary>{label}</summary>
      <pre className="x-code">{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}

export function StationNav({ previous, next }: { previous?: { id: string; label: string }; next?: { id: string; label: string } }) {
  return (
    <nav className="x-station-nav" aria-label="Inspection stations">
      {previous ? (
        <Link to="/$section" params={{ section: previous.id }} className="x-btn">
          <ArrowLeft />
          {previous.label}
        </Link>
      ) : (
        <span />
      )}
      {next && (
        <Link to="/$section" params={{ section: next.id }} className="x-btn x-btn-p">
          {next.label}
          <ArrowRight />
        </Link>
      )}
    </nav>
  );
}

export function sessionFindings(session: Session) {
  return session.report.findings ?? session.findings ?? [];
}

export function ExpertOnly({ children }: { children: ReactNode }) {
  const { lens } = useXflash();
  return lens === "expert" ? <>{children}</> : null;
}

export function BuyerOnly({ children }: { children: ReactNode }) {
  const { lens } = useXflash();
  return lens === "buyer" ? <>{children}</> : null;
}
