import { XButton } from "@/components/x/Button";
import { Link, useNavigate, useRouterState } from "@tanstack/react-router";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Command, LoaderCircle, Printer, ScanLine, Search, Wifi, WifiOff } from "lucide-react";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { EXTRA_PAGES, SECTIONS, useXflash, type Status } from "@/lib/xflash";
import { type Session } from "@/lib/xflash-api";

type Cmd = { group: string; label: string; kbd?: string; disabled?: boolean; run: () => void };

function sectionDotStatus(sectionId: string, session: Session | null): Status {
  if (!session) return "none";
  const findings = session.report.findings ?? session.findings ?? [];
  const manual = session.manual_checks ?? {};
  const coverage = session.report.coverage ?? session.coverage ?? {};

  const matchFinding = (pattern: RegExp): Status => {
    const relevant = findings.filter((f) => pattern.test(`${f.component} ${f.code}`));
    if (relevant.some((f) => f.severity === "critical" || f.severity === "high")) return "bd";
    if (relevant.some((f) => f.severity === "warning")) return "wn";
    return "none";
  };

  if (sectionId === "storage") {
    const f = matchFinding(/storage|nvme|drive/i);
    if (f !== "none") return f;
    return coverage["storage_devices"] === "passed" ? "ok" : "none";
  }
  if (sectionId === "claims") {
    const f = matchFinding(/claim/i);
    if (f !== "none") return f;
    if (coverage["memory_capacity_claim"] === "passed" || coverage["storage_capacity_claim"] === "passed") return "ok";
    return "none";
  }
  if (sectionId === "screen") {
    const st = manual["display_pixels"]?.status;
    return st === "failed" ? "bd" : st === "passed" ? "ok" : "none";
  }
  if (sectionId === "ports") {
    const st = manual["ports_usb_display"]?.status;
    return st === "failed" ? "bd" : st === "passed" ? "ok" : "none";
  }
  if (sectionId === "audio") {
    const cam = manual["webcam_mic"]?.status;
    const spk = manual["speakers_audio"]?.status;
    if (cam === "failed" || spk === "failed") return "bd";
    if (cam === "passed" && spk === "passed") return "ok";
    if (cam === "passed" || spk === "passed") return "wn";
    return "none";
  }
  if (sectionId === "input") {
    const kb = manual["keyboard_response"]?.status;
    const tp = manual["trackpad_gestures"]?.status;
    if (kb === "failed" || tp === "failed") return "bd";
    if (kb === "passed" && tp === "passed") return "ok";
    if (kb === "passed" || tp === "passed") return "wn";
    return "none";
  }
  if (sectionId === "cooling") {
    const st = manual["fans_thermals"]?.status;
    return st === "failed" ? "bd" : st === "passed" ? "ok" : "none";
  }
  if (sectionId === "os") {
    return session.snapshot.system_extended?.is_recent_wipe ? "wn" : session.snapshot.system_extended?.os_name ? "ok" : "none";
  }
  if (sectionId === "safety") {
    const st = manual["chassis_battery_swelling"]?.status;
    return st === "failed" ? "bd" : st === "passed" ? "ok" : "none";
  }
  return "none";
}

export function AppShell({ children }: { children: ReactNode }) {
  const { lens, setLens, toggleLens, engineState, syncLive, health, refreshHealth, probe, inspectionAuthorized, inspectLive, session, busy, savePortable } = useXflash();
  const navigate = useNavigate();
  const path = useRouterState({ select: (state) => state.location.pathname });
  const [palette, setPalette] = useState(false);

  const autoDetect = useCallback(async () => {
    if (busy) return;
    try {
      const result = await probe();
      const model = result.system?.["model"];
      toast.success(
        typeof model === "string"
          ? `Detected ${model}. Review values in Inspection setup.`
          : "Hardware values detected. Review them in Inspection setup.",
      );
      void navigate({ to: "/" });
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Hardware auto-detect failed.");
    }
  }, [busy, probe, navigate]);

  const printCert = useCallback(() => {
    if (!session) {
      toast.error("Run or load an inspection before printing an inspection record.");
      return;
    }
    if (path === "/certificate") {
      window.print();
      return;
    }
    void navigate({ to: "/$section", params: { section: "certificate" } });
  }, [navigate, session, path]);

  const saveReport = useCallback(async () => {
    if (!session) {
      toast.error("Run or load an inspection before saving a report.");
      return;
    }
    try {
      const result = await savePortable();
      toast.success(`Saved ${result.html_file} and ${result.json_file} to ${result.directory}.`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save the report.");
    }
  }, [session, savePortable]);

  const commands: Cmd[] = useMemo(
    () => [
      { group: "Actions", label: "Run live hardware inspection", disabled: !inspectionAuthorized || busy !== null, run: () => void inspectLive({}, "").catch(() => {}) },
      { group: "Actions", label: "Auto-detect host hardware", disabled: busy !== null, run: () => void autoDetect() },
      { group: "Actions", label: "Print inspection record", disabled: !session, kbd: "Ctrl P", run: printCert },
      { group: "Actions", label: "Save HTML and JSON reports", disabled: !session, run: () => void saveReport() },
      { group: "Go to", label: "Diagnostics overview", run: () => void navigate({ to: "/" }) },
      ...SECTIONS.map((section) => ({
        group: "Go to",
        label: section.label,
        run: () => void navigate({ to: "/$section", params: { section: section.id } }),
      })),
      ...EXTRA_PAGES.map((page) => ({
        group: "Go to",
        label: page.label,
        run: () => void navigate({ to: "/$section", params: { section: page.id } }),
      })),
      { group: "View", label: lens === "buyer" ? "Switch to Expert lens" : "Switch to Buyer lens", kbd: "M", run: toggleLens },
    ],
    [autoDetect, inspectionAuthorized, inspectLive, printCert, saveReport, navigate, lens, toggleLens, busy, session],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      const typing = (event.target as HTMLElement)?.closest("input, textarea, select, [contenteditable=true]");
      if (path === "/input" && !event.ctrlKey && !event.metaKey && !event.altKey) return;
      if (((event.ctrlKey || event.metaKey) && key === "k") || (event.altKey && key === "e")) {
        event.preventDefault();
        setPalette((open) => !open);
      } else if ((event.ctrlKey || event.metaKey) && key === "p") {
        event.preventDefault();
        printCert();
      } else if (key === "m" && !typing && !palette && !event.ctrlKey && !event.metaKey && !event.altKey) {
        toggleLens();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [palette, printCert, toggleLens, path]);

  return (
    <div className={`x-app x-lens-${lens} min-h-screen bg-background pb-32 text-foreground`}>
      <a className="x-skip" href="#main-content">
        Skip to main content
      </a>
      <header className="x-bar">
        <Link to="/" className="x-brand" aria-label="Xflash diagnostics home">
          <svg width="24" height="24" viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <circle cx="32" cy="32" r="22" stroke="var(--x-pass)" strokeWidth="5" strokeDasharray="106 28" strokeLinecap="round" />
            <circle cx="50" cy="18" r="4" fill="var(--x-warn)" />
            <polygon points="32,19 41,32 32,45 23,32" fill="var(--x-pass)" />
          </svg>
          <span>Xflash</span>
          <span className="x-brand-sub">{lens === "expert" ? "EXPERT" : "BUYER"}</span>
        </Link>
        <XButton className="x-cmd max-md:hidden" onClick={() => setPalette(true)} aria-label="Open command palette">
          <span>Search tests, sections, or actions</span>
          <kbd className="x-kbd">Ctrl K</kbd>
        </XButton>
        <div className="x-bar-actions">
          <XButton
            id="appModeBadge"
            className={`x-connection ${engineState}`}
            title={
              engineState === "connected"
                ? `${health?.application ?? "Xflash"} ${health?.version ?? ""} · ${health?.portable_mode ? "USB PORTABLE" : "LOCAL SYSTEM"}`
                : "Local engine connection"
            }
            onClick={() => void refreshHealth()}
            disabled={engineState === "checking"}
            aria-label={engineState === "connected" ? "Recheck local engine connection" : "Retry local engine connection"}
          >
            {engineState === "connected" ? <Wifi /> : engineState === "checking" ? <LoaderCircle className="animate-spin" /> : <WifiOff />}
            <span className="max-sm:hidden">
              {engineState === "connected"
                ? `${health?.portable_mode ? "USB PORTABLE" : "LOCAL SYSTEM"}${health?.desktop_mode ? " · DESKTOP" : ""}${syncLive ? " · SYNC" : ""}`
                : engineState === "checking"
                  ? "Connecting"
                  : "Offline"}
            </span>
          </XButton>
          <XButton className="x-btn x-icon-btn md:hidden" onClick={() => setPalette(true)} aria-label="Open command palette">
            <Search />
          </XButton>
          <XButton className="x-btn max-sm:hidden" onClick={printCert} disabled={!session}>
            <Printer />
            {lens === "expert" ? "Technical report" : "Print inspection record"}
          </XButton>
          <XButton
            id="autoDetectBtn"
            className="x-btn x-btn-p"
            onClick={() => void autoDetect()}
            disabled={busy !== null}
            aria-label="Auto-detect hardware"
            title="Auto-detect hardware"
          >
            {busy === "probe" ? <LoaderCircle className="animate-spin" /> : <ScanLine />}
            <span className="max-sm:hidden">{busy === "probe" ? "Detecting…" : "Auto-detect hardware"}</span>
          </XButton>
        </div>
      </header>

      {children}

      <nav className="x-dock" aria-label="Diagnostics sections">
        <div className="x-lens" role="group" aria-label="Detail level">
          <XButton id="buyerLensBtn" className={lens === "buyer" ? "on" : ""} aria-pressed={lens === "buyer"} onClick={() => setLens("buyer")}>
            Buyer
          </XButton>
          <XButton id="expertLensBtn" className={lens === "expert" ? "on" : ""} aria-pressed={lens === "expert"} onClick={() => setLens("expert")}>
            Expert
          </XButton>
        </div>
        <div className="x-dock-scroll">
          <Link to="/" className={`x-dock-item ${path === "/" ? "on" : ""}`} aria-current={path === "/" ? "page" : undefined}>
            Diagnostics
          </Link>
          {SECTIONS.map((section) => {
            const dot = sectionDotStatus(section.id, session);
            return (
              <Link
                key={section.id}
                to="/$section"
                params={{ section: section.id }}
                className={`x-dock-item ${path === `/${section.id}` ? "on" : ""}`}
                aria-current={path === `/${section.id}` ? "page" : undefined}
                aria-label={section.label}
              >
                {dot !== "none" && <i className={`x-dot ${dot}`} aria-hidden="true" />}
                {section.label}
              </Link>
            );
          })}
          {lens === "expert" && (
            <Link
              to="/$section"
              params={{ section: "hardware" }}
              className={`x-dock-item ${path === "/hardware" ? "on" : ""}`}
              aria-current={path === "/hardware" ? "page" : undefined}
            >
              Hardware
            </Link>
          )}
        </div>
      </nav>

      {palette && <Palette commands={commands} onClose={() => setPalette(false)} />}
    </div>
  );
}

function Palette({ commands, onClose }: { commands: Cmd[]; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const results = useRef<HTMLDivElement>(null);
  const list = commands.filter((command) => command.label.toLowerCase().includes(query.toLowerCase()));

  useEffect(() => input.current?.focus(), []);
  useEffect(() => setSelected(0), [query]);
  useEffect(() => {
    results.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [onClose]);

  const run = (command?: Cmd) => {
    if (!command || command.disabled) return;
    onClose();
    command.run();
  };

  let lastGroup = "";
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent instant className="x-palette" aria-describedby={undefined}>
        <DialogTitle className="sr-only">Command palette</DialogTitle>
        <div className="x-palette-input">
          <Command aria-hidden="true" />
          <input
            ref={input}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setSelected((value) => Math.max(0, Math.min(list.length - 1, value + 1)));
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setSelected((value) => Math.max(0, value - 1));
              } else if (event.key === "Enter") {
                run(list[selected]);
              }
            }}
            placeholder="Type a command or section"
            aria-label="Search commands"
            role="combobox"
            aria-expanded="true"
            aria-autocomplete="list"
            aria-activedescendant={list[selected] ? `command-${selected}` : undefined}
            aria-controls="command-results"
          />
          <kbd className="x-kbd">Esc</kbd>
        </div>
        <div ref={results} className="x-palette-results" id="command-results" role="listbox" aria-label="Commands">
          {list.length === 0 && <p className="px-5 py-6 text-sm text-x-text-3">No matching command.</p>}
          {list.map((command, index) => {
            const header = command.group !== lastGroup ? command.group : null;
            lastGroup = command.group;
            return (
              <div key={command.label}>
                {header && <div className="x-palette-group">{header}</div>}
                <XButton
                  id={`command-${index}`}
                  role="option"
                  disabled={command.disabled}
                  tabIndex={-1}
                  aria-selected={index === selected}
                  className={`x-pal-item ${index === selected ? "sel" : ""}`}
                  onMouseEnter={() => setSelected(index)}
                  onClick={() => run(command)}
                >
                  <span>{command.label}</span>
                  {command.kbd && <kbd className="x-kbd">{command.kbd}</kbd>}
                </XButton>
              </div>
            );
          })}
        </div>
      </DialogContent>
    </Dialog>
  );
}
