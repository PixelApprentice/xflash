import { useEffect, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowRight, Check, ClipboardCheck, Copy, Laptop, SearchCheck, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { XButton } from "@/components/x/Button";
import { buyerEvidence, physicalChecks } from "@/lib/buyer-evidence";
import { computeBatteryHealth, computeMemoryGib, computeStorageTotalGb } from "@/lib/inspection-evidence";
import { useXflash } from "@/lib/xflash";
import { xflashApi, type BargainingAdvice, type Session } from "@/lib/xflash-api";
import { formatValue, StatusBadge } from "./ui";

export function BuyerProgress({ session }: { session: Session | null }) {
  const summary = session ? buyerEvidence(session) : null;
  return (
    <ol className="x-buyer-progress" aria-label="Purchase inspection progress">
      <li className={session ? "complete" : "current"} aria-current={!session ? "step" : undefined}>
        <Laptop aria-hidden="true" />
        <div>
          <strong>1. Laptop & listing</strong>
          <span>{session ? "Inspection collected" : "Not inspected yet"}</span>
        </div>
      </li>
      <li className={session ? "complete" : ""}>
        <SearchCheck aria-hidden="true" />
        <div>
          <strong>2. Hardware evidence</strong>
          <span>{summary ? `${summary.issues.length} flagged · ${summary.unavailable} unavailable` : "Awaiting measurements"}</span>
        </div>
      </li>
      <li className={summary?.remaining === 0 ? "complete" : summary ? "current" : ""} aria-current={summary && summary.remaining > 0 ? "step" : undefined}>
        <ClipboardCheck aria-hidden="true" />
        <div>
          <strong>3. In-person checks</strong>
          <span>{summary ? `${summary.completed} of ${physicalChecks.length} recorded` : `0 of ${physicalChecks.length} recorded`}</span>
        </div>
      </li>
    </ol>
  );
}

export function BuyerReadiness() {
  return (
    <section className="x-buyer-readiness" aria-label="Purchase inspection scope">
      <h2>A closer look before you pay</h2>
      <p className="x-section-intro">
        Battery condition, drive health, and the seller’s specifications—not just whether the laptop powers on.
      </p>
      <dl className="x-buyer-scope">
        <div>
          <dt>Battery & storage</dt>
          <dd>Reported capacity, charge cycles, NVMe endurance, and controller error counters</dd>
        </div>
        <div>
          <dt>Listing accuracy</dt>
          <dd>Paste the seller’s listing text offline to compare advertised specs against measured hardware</dd>
        </div>
        <div>
          <dt>Hands-on condition</dt>
          <dd>Interactive studios for pixels, speakers, microphone, camera, keyboard, trackpad, ports, and cooling</dd>
        </div>
      </dl>
      <div className="x-buyer-caution">
        <ShieldAlert aria-hidden="true" />
        <p>
          No purchase verdict yet. Missing measurements, physical chassis damage, battery swelling, and seller account removal
          always require in-person verification.
        </p>
      </div>
      <div className="x-buyer-links">
        <Link to="/$section" params={{ section: "screen" }}>
          Screen test
          <ArrowRight />
        </Link>
        <Link to="/$section" params={{ section: "input" }}>
          Keyboard test
          <ArrowRight />
        </Link>
        <Link to="/$section" params={{ section: "safety" }}>
          Purchase safety
          <ArrowRight />
        </Link>
      </div>
    </section>
  );
}

export function BuyerReview({ session, onReviewChecks }: { session: Session; onReviewChecks: () => void }) {
  const { lastPulse } = useXflash();
  const summary = buyerEvidence(session);
  const snapshot = session.snapshot;
  const memory = computeMemoryGib(snapshot.memory);
  const storage = computeStorageTotalGb(snapshot.storage);
  const batteryHealth = computeBatteryHealth(snapshot.battery);
  const wearPct = batteryHealth !== undefined ? Math.max(0, 100 - batteryHealth) : null;
  const findings = session.report.findings ?? session.findings ?? [];
  const coverage = session.report.coverage ?? session.coverage ?? {};
  const evaluatedMatch = (value?: string) => value === "passed" ? true : ["high", "warning", "critical"].includes(value ?? "") ? false : null;
  const ramMatch = evaluatedMatch(coverage["memory_capacity_claim"]);
  const storageMatch = evaluatedMatch(coverage["storage_capacity_claim"]);
  const drives = snapshot.storage?.devices;
  const mediaErrors = drives?.length && drives.every((drive) => typeof drive.media_errors === "number")
    ? drives.reduce((sum, drive) => sum + (drive.media_errors ?? 0), 0)
    : null;
  const rawPrice = snapshot.claims?.asking_price ?? snapshot.claims?.price ?? session.claims?.asking_price ?? session.claims?.price ?? null;
  const askingPrice = typeof rawPrice === "number" ? rawPrice : rawPrice !== null ? Number(rawPrice) : null;

  const [advice, setAdvice] = useState<BargainingAdvice | null>(null);
  const [copied, setCopied] = useState(false);
  const copyTimer = useRef<number | null>(null);

  useEffect(() => () => { if (copyTimer.current) window.clearTimeout(copyTimer.current); }, []);

  useEffect(() => {
    let active = true;
    xflashApi
      .bargainingAdvice({
        findings,
        ram_match: ramMatch,
        storage_match: storageMatch,
        battery_wear_pct: wearPct,
        thermal_throttling: lastPulse?.sensor_available ? lastPulse.throttle_detected : null,
        media_errors: mediaErrors,
        asking_price: askingPrice,
      })
      .then((res) => {
        if (active) setAdvice(res);
      })
      .catch(() => {
        if (active) setAdvice(null);
      });
    return () => {
      active = false;
    };
  }, [session.id, ramMatch, storageMatch, wearPct, lastPulse?.throttle_detected, mediaErrors, askingPrice, findings]);

  const copyScript = async () => {
    if (!advice?.negotiation_script) return;
    try {
      await navigator.clipboard.writeText(advice.negotiation_script);
      setCopied(true);
      if (copyTimer.current) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopied(false), 2000);
      toast.success("Negotiation script copied to clipboard.");
    } catch {
      toast.error("Clipboard access unavailable in this browser context.");
    }
  };

  return (
    <section className="x-buyer-review" aria-label="Purchase evidence summary">
      <div className="x-buyer-metrics">
        <div>
          <strong>{summary.issues.length}</strong>
          <span>Hardware concerns</span>
        </div>
        <div>
          <strong>
            {summary.passed}
            <small> / {summary.total}</small>
          </strong>
          <span>Automatic checks passed</span>
        </div>
        <div>
          <strong>{summary.unavailable}</strong>
          <span>Unavailable or not run</span>
        </div>
        <div>
          <strong>
            {summary.completed}
            <small> / {physicalChecks.length}</small>
          </strong>
          <span>Physical checks recorded</span>
        </div>
      </div>

      <div className="x-buyer-review-grid">
        <section>
          <h3>What’s actually in the laptop</h3>
          <dl className="x-buyer-specs">
            <div>
              <dt>Processor</dt>
              <dd>{formatValue(snapshot.cpu?.["model"])}</dd>
            </div>
            <div>
              <dt>Memory</dt>
              <dd>{memory === undefined ? "Not measured" : `${memory.toFixed(1)} GiB`}</dd>
            </div>
            <div>
              <dt>Storage</dt>
              <dd>{storage === undefined ? "Not measured" : `${Math.round(storage)} GB`}</dd>
            </div>
            <div>
              <dt>Screen</dt>
              <dd>{formatValue(snapshot.display?.["resolution"])}</dd>
            </div>
            <div>
              <dt>Clean wipe</dt>
              <dd>
                {snapshot.system_extended?.refurbish_status
                  ? String(snapshot.system_extended.refurbish_status)
                  : "Not recorded"}
              </dd>
            </div>
          </dl>
        </section>
        <section className="x-buyer-next">
          <h3>Before you decide</h3>
          <p>
            {summary.failed.length
              ? `${summary.failed.length} physical check(s) failed. Resolve these concerns with the seller before proceeding.`
              : summary.remaining
                ? `${summary.remaining} physical checks still need a recorded outcome. Automated checks do not cover the laptop’s entire condition.`
                : "All physical checks have an outcome. Review failures, exclusions, and missing measurements before deciding."}
          </p>
          {summary.failed.map((check) => (
            <div key={check.id} className="x-buyer-failed">
              <span>{check.title}</span>
              <StatusBadge status="failed" />
            </div>
          ))}
          {summary.next && (
            <Link to="/$section" params={{ section: summary.next.section }} className="x-btn">
              {summary.next.title}
              <ArrowRight />
            </Link>
          )}
          <a className="x-link" href="#buyer-physical-checks" onClick={onReviewChecks}>
            Review physical checklist
          </a>
        </section>
      </div>

      {advice && (
        <div id="bargainingAdviceCard" className="x-slip">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <strong className="text-lg">Discussion & illustrative price guidance</strong>
            <StatusBadge status={advice.verdict_code === "CRITICAL_REVIEW" ? "critical" : advice.verdict_code === "DISCUSS_FINDINGS" ? "warning" : "inconclusive"}>
              {advice.verdict_code.replace(/_/g, " ")}
            </StatusBadge>
          </div>
          <p id="bargainingAdviceSummary" className="x-muted">
            {advice.summary}
          </p>
          {advice.asking_price_usd !== null && (
            <div className="x-slip-prices">
              <div>
                <span className="text-xs text-x-text-3">Asking price</span>
                <strong>${advice.asking_price_usd}</strong>
              </div>
              {advice.fair_offer_usd !== null && (
                <div>
                  <span className="text-xs text-x-text-3">Suggested offer</span>
                  <strong>${advice.fair_offer_usd}</strong>
                </div>
              )}
              <div>
                <span className="text-xs text-x-text-3">Estimated wear / mismatch offset</span>
                <strong>−${advice.suggested_discount_usd}</strong>
              </div>
            </div>
          )}
          {advice.bargaining_points.length > 0 && (
            <ul id="bargainingAdviceList">
              {advice.bargaining_points.map((point, idx) => (
                <li key={idx}>{point}</li>
              ))}
            </ul>
          )}
          <q>{advice.negotiation_script}</q>
          <div className="x-button-row">
            <XButton className="x-btn" onClick={() => void copyScript()}>
              {copied ? <Check /> : <Copy />}
              {copied ? "Copied script" : "Copy script"}
            </XButton>
            <Link to="/$section" params={{ section: "certificate" }} className="x-btn">
              Show seller inspection record
            </Link>
          </div>
          <p className="x-form-note">
            Calculated locally from supplied measurements—not a purchase recommendation, repair diagnosis, market valuation, or substitute for physical checks.
          </p>
        </div>
      )}
    </section>
  );
}
