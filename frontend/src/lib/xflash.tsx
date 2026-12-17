import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import {
  apiUrl,
  xflashApi,
  type Claims,
  type CpuPulseResult,
  type Health,
  type PortableExport,
  type Session,
  type Snapshot,
} from "@/lib/xflash-api";

export type Lens = "buyer" | "expert";
export type Status = "ok" | "wn" | "bd" | "none";
export type EngineState = "checking" | "connected" | "disconnected";

export type Section = {
  id: string;
  label: string;
};

export const SECTIONS: Section[] = [
  { id: "storage", label: "Storage" },
  { id: "claims", label: "Claims" },
  { id: "ports", label: "Ports" },
  { id: "screen", label: "Screen" },
  { id: "audio", label: "Audio" },
  { id: "input", label: "Input" },
  { id: "cooling", label: "Cooling" },
  { id: "os", label: "OS" },
  { id: "history", label: "History" },
  { id: "safety", label: "Safety" },
];

export const EXTRA_PAGES: Section[] = [
  { id: "hardware", label: "Hardware profile" },
  { id: "findings", label: "Findings" },
  { id: "certificate", label: "Inspection record" },
];

export const findPage = (id: string) => [...SECTIONS, ...EXTRA_PAGES].find((s) => s.id === id);

type XflashContext = {
  lens: Lens;
  setLens: (lens: Lens) => void;
  toggleLens: () => void;
  engineState: EngineState;
  syncLive: boolean;
  health: Health | null;
  refreshHealth: () => Promise<boolean>;
  session: Session | null;
  setSession: (session: Session | null) => void;
  probed: Snapshot | null;
  lastPulse: CpuPulseResult | null;
  setLastPulse: (pulse: CpuPulseResult | null) => void;
  busy: string | null;
  probe: () => Promise<Snapshot>;
  inspectionAuthorized: boolean;
  setInspectionAuthorized: (authorized: boolean) => void;
  inspectLive: (claims: Claims, notes?: string) => Promise<Session>;
  importSnapshot: (snapshot: Snapshot, notes?: string) => Promise<Session>;
  recordManual: (checkName: string, status: string, notes?: string) => Promise<void>;
  savePortable: () => Promise<PortableExport>;
};

const XflashCtx = createContext<XflashContext | null>(null);

export function XflashProvider({ children }: { children: ReactNode }) {
  const [lens, setLensState] = useState<Lens>("buyer");
  const [engineState, setEngineState] = useState<EngineState>("checking");
  const [syncLive, setSyncLive] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [probed, setProbed] = useState<Snapshot | null>(null);
  const [lastPulse, setLastPulse] = useState<CpuPulseResult | null>(null);
  const [inspectionAuthorized, setInspectionAuthorized] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const sessionRef = useRef<Session | null>(null);
  sessionRef.current = session;

  const setLens = useCallback((next: Lens) => {
    setLensState(next);
    window.localStorage.setItem("xflash-lens", next);
    window.localStorage.setItem("lbk_expert_mode", String(next === "expert"));
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlLens = params.get("lens");
    if (urlLens === "buyer" || urlLens === "pixel") {
      setLens("buyer");
    } else if (urlLens === "expert") {
      setLens("expert");
    } else {
      const saved = window.localStorage.getItem("xflash-lens");
      const legacy = window.localStorage.getItem("lbk_expert_mode") === "true" ? "expert" : "buyer";
      setLensState(saved === "buyer" || saved === "expert" ? saved : legacy);
    }

    const urlSession = params.get("session");
    if (urlSession) {
      xflashApi
        .session(urlSession)
        .then((loaded) => {
          setSession(loaded);
          setEngineState("connected");
        })
        .catch(() => {
          toast.error(`Could not load handed-off session ${urlSession}.`);
        });
    }
  }, [setLens]);

  const refreshHealth = useCallback(async () => {
    setEngineState("checking");
    try {
      const next = await xflashApi.health();
      setHealth(next);
      setEngineState("connected");
      return true;
    } catch {
      setHealth(null);
      setEngineState("disconnected");
      return false;
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
  }, [refreshHealth]);

  useEffect(() => {
    if (engineState !== "connected" || !health?.live_sync || typeof EventSource === "undefined") {
      setSyncLive(false);
      return;
    }
    const es = new EventSource(apiUrl("/api/events"));
    es.onopen = () => setSyncLive(true);
    es.onerror = () => setSyncLive(false);
    es.addEventListener("session_sync", (event) => {
      try {
        const data = JSON.parse((event as MessageEvent<string>).data) as { type?: string; session_id?: string };
        const current = sessionRef.current;
        if (!data.session_id) return;
        if (data.type === "session_deleted") {
          if (current?.id === data.session_id) {
            setSession(null);
            toast.info(`Session ${data.session_id} was deleted.`);
          }
          return;
        }
        if (data.type === "manual_updated" && current?.id === data.session_id) {
          void xflashApi.session(data.session_id).then((updated) => setSession(updated)).catch(() => undefined);
          return;
        }
        if (data.type === "session_saved" && (!current || current.id === data.session_id)) {
          void xflashApi.session(data.session_id).then((updated) => setSession(updated)).catch(() => undefined);
        }
      } catch {
        /* Ignore malformed sync events. */
      }
    });
    return () => {
      setSyncLive(false);
      es.close();
    };
  }, [engineState, health?.live_sync]);

  const probe = useCallback(async () => {
    setBusy("probe");
    try {
      const result = await xflashApi.probe();
      setProbed(result);
      setEngineState("connected");
      return result;
    } finally {
      setBusy(null);
    }
  }, []);

  const runSession = useCallback(async (kind: string, operation: () => Promise<Session>) => {
    setBusy(kind);
    try {
      const result = await operation();
      setSession(result);
      setEngineState("connected");
      return result;
    } finally {
      setBusy(null);
    }
  }, []);

  const inspectLive = useCallback(
    async (claims: Claims, notes?: string) => {
      if (!inspectionAuthorized) throw new Error("Confirm inspection authorization first.");
      setInspectionAuthorized(false);
      return runSession("live", () => xflashApi.inspectLive(claims, notes));
    },
    [inspectionAuthorized, runSession],
  );

  const importSnapshot = useCallback(
    (snapshot: Snapshot, notes?: string) => runSession("import", () => xflashApi.inspectSnapshot(snapshot, notes)),
    [runSession],
  );

  const recordManual = useCallback(
    async (checkName: string, status: string, notes?: string) => {
      if (!session) throw new Error("Run or load an inspection first.");
      const result = await xflashApi.recordManual(session.id, checkName, status, notes);
      setSession((current) => (current?.id === session.id ? { ...current, manual_checks: result.manual_checks } : current));
    },
    [session],
  );

  const savePortable = useCallback(() => {
    if (!session) return Promise.reject(new Error("Run or load an inspection first."));
    return xflashApi.exportPortable(session.id);
  }, [session]);

  return (
    <XflashCtx.Provider
      value={{
        lens,
        setLens,
        toggleLens: () => setLens(lens === "buyer" ? "expert" : "buyer"),
        engineState,
        syncLive,
        health,
        refreshHealth,
        session,
        setSession,
        probed,
        lastPulse,
        setLastPulse,
        busy,
        probe,
        inspectionAuthorized,
        setInspectionAuthorized,
        inspectLive,
        importSnapshot,
        recordManual,
        savePortable,
      }}
    >
      {children}
    </XflashCtx.Provider>
  );
}

export function useXflash() {
  const context = useContext(XflashCtx);
  if (!context) throw new Error("useXflash must be used inside XflashProvider");
  return context;
}

export const LensProvider = XflashProvider;
export const useLens = () => {
  const { lens, setLens, toggleLens } = useXflash();
  return { lens, setLens, toggleLens };
};
