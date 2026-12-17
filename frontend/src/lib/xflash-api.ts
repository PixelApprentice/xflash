export type Claims = {
  model?: string;
  ram_gib?: number;
  storage_capacity_gb?: number;
  cpu?: string;
  cpu_model?: string;
  gpu_model?: string;
  display_resolution?: string;
  price?: number;
  asking_price?: number;
  listing_url?: string;
};

export type ParsedListing = {
  model?: string;
  ram_gib?: number;
  storage_gb?: number;
  cpu_model?: string;
  gpu_model?: string;
  display_resolution?: string;
  asking_price?: number;
};

export type BargainingAdvice = {
  suggested_discount_usd: number;
  verdict_code: "INSUFFICIENT_EVIDENCE" | "CRITICAL_REVIEW" | "DISCUSS_FINDINGS" | "NO_PRICE_ADJUSTMENT_EVIDENCE";
  summary: string;
  bargaining_points: string[];
  asking_price_usd: number | null;
  fair_offer_usd: number | null;
  negotiation_script: string;
};

export type Battery = {
  design_capacity_mwh?: number;
  full_charge_capacity_mwh?: number;
  cycle_count?: number | null;
  reported_maximum_capacity_pct?: number;
  health_percentage?: number;
  health_pct?: number;
  charge_percentage?: number;
  is_charging?: boolean | null;
  status?: string;
  technology?: string;
  voltage_uv?: number;
  model?: string;
  source?: string;
};

export type StorageDevice = {
  model?: string;
  device_node?: string;
  protocol?: string;
  capacity_bytes?: number;
  capacity_gb?: number;
  nvme_percentage_used?: number;
  nvme_critical_warning?: number;
  media_errors?: number;
  reallocated_sectors?: number;
  pending_sectors?: number;
  uncorrectable_errors?: number;
  available_spare?: number;
  self_test_status?: string;
  temperature_c?: number;
  power_on_hours?: number;
  power_cycles?: number;
  source?: string;
};

export type ThermalZone = {
  zone: string;
  type: string;
  temp_c: number;
};

export type Thermals =
  | {
      zones?: ThermalZone[];
      average_temp_c?: number | null;
      max_temp_c?: number | null;
      cpu_temp_c?: number | null;
      source?: string;
    }
  | ThermalZone[];

export type FanReading = {
  hwmon?: string;
  fan_id?: string;
  label?: string;
  rpm?: number;
  source?: string;
};

export type FanTelemetry = {
  fans?: FanReading[];
  fan_count?: number;
  source?: string;
};

export type FanProfiles = {
  supported: boolean;
  current: string;
  choices: string[];
  source?: string;
  reason?: string;
};

export type CpuPulseResult = {
  duration_seconds: number;
  worker_count: number;
  initial_temp_c: number | null;
  peak_temp_c: number | null;
  temp_rise_c: number | null;
  thermal_ramp_rate: number | null;
  initial_fan_rpm: number | null;
  peak_fan_rpm: number | null;
  fan_rpm_rise: number | null;
  sensor_available: boolean;
  throttle_detected: boolean | null;
  status: string;
};

export type UsbDevice = {
  port_id?: string;
  product?: string;
  manufacturer?: string;
  speed_mbps?: string;
  speed_label?: string;
  removable?: boolean;
  device_type?: string;
};

export type DisplayConnector = {
  connector?: string;
  name?: string;
  card?: string;
  status?: string;
  modes?: string[];
  resolution?: string | null;
  is_external?: boolean;
  port_type?: string;
};

export type AcAdapter = {
  name?: string;
  online?: boolean | null;
  wattage_w?: number | null;
  source?: string;
};

export type PortsData = {
  usb?: UsbDevice[];
  display_ports?: DisplayConnector[];
  ac_charging?: AcAdapter | null;
  source?: string;
};

export type NetworkAdapter = {
  interface: string;
  state: string;
  type?: string;
  is_up?: boolean;
};

export type NetworkData = {
  adapters?: NetworkAdapter[];
  interfaces?: NetworkAdapter[];
  rfkill_raw?: string;
  source?: string;
};

export type SystemExtended = {
  os_name?: string;
  os_version?: string;
  os_id?: string;
  os_pretty_name?: string;
  kernel_version?: string;
  cpu_arch?: string;
  cpu_bits?: number;
  boot_firmware?: string;
  partition_table?: string;
  root_fs_type?: string;
  root_device?: string;
  root_size?: string;
  touchscreen_detected?: boolean;
  touchscreen_device?: string;
  backlight_type?: string;
  os_install_date?: string;
  os_install_age_days?: number | null;
  os_install_age_estimate?: string;
  os_install_source?: string;
  refurbish_status?: string;
  is_recent_wipe?: boolean;
  source?: string;
};

export type Snapshot = {
  schema_version?: string;
  inspection?: { id?: string; collected_at?: string; operator_notes?: string };
  system?: Record<string, unknown>;
  system_extended?: SystemExtended & Record<string, unknown>;
  claims?: Claims;
  battery?: Battery | null;
  storage?: {
    total_capacity_gb?: number;
    capacity_gb?: number;
    model?: string;
    bus_type?: string;
    devices?: StorageDevice[];
    source?: string;
  };
  memory?: {
    total_bytes?: number | null;
    available_bytes?: number | null;
    total_gib?: number;
    source?: string;
  };
  cpu?: Record<string, unknown>;
  gpu?: Record<string, unknown>;
  display?: Record<string, unknown> | null;
  ac_adapter?: AcAdapter | null;
  thermals?: Thermals;
  ports?: PortsData;
  network?: NetworkData;
  fans?: FanTelemetry;
  fan_profiles?: FanProfiles;
  [key: string]: unknown;
};

export type Finding = {
  id?: number;
  code: string;
  severity: "info" | "inconclusive" | "warning" | "high" | "critical" | string;
  component: string;
  title: string;
  details: string;
  evidence?: Record<string, unknown>;
  recommended_action?: string;
  confidence?: string;
  source?: string | null;
};

export type Report = {
  report_schema_version?: string;
  inspection_id?: string;
  generated_by?: string;
  risk_state?: string;
  checks_evaluated?: Record<string, boolean>;
  coverage?: Record<string, string>;
  finding_count?: number;
  findings?: Finding[];
  limitations?: string[];
};

export type ManualCheck = { status: string; notes?: string; checked_at?: string };

export type Session = {
  id: string;
  created_at?: string;
  updated_at?: string;
  operator_notes?: string;
  risk_state?: string;
  finding_count?: number;
  system_model?: string;
  platform?: string;
  snapshot: Snapshot;
  report: Report;
  claims?: Claims;
  findings?: Finding[];
  coverage?: Record<string, string>;
  manual_checks?: Record<string, ManualCheck>;
};

export type SessionSummary = Pick<
  Session,
  "id" | "created_at" | "operator_notes" | "risk_state" | "finding_count" | "system_model" | "platform"
>;

export type Health = {
  status: string;
  application: string;
  version: string;
  offline_mode: boolean;
  portable_mode: boolean;
  desktop_mode?: boolean;
  db_path?: string;
  reports_dir?: string;
  live_sync?: boolean;
};

export type PortableExport = {
  success: boolean;
  session_id: string;
  html_file: string;
  json_file: string;
  directory: string;
};

export class ApiError extends Error {
  status: number | undefined;
  constructor(message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const envBase = (import.meta.env["VITE_XFLASH_API_BASE"] as string | undefined) ?? "";

export function getApiBase() {
  if (typeof window !== "undefined") {
    const override = window.localStorage.getItem("xflash-api-base");
    if (override !== null) return override.replace(/\/$/, "");
  }
  return envBase.replace(/\/$/, "");
}

export function apiUrl(path: string) {
  return `${getApiBase()}${path}`;
}

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1", "[::1]"]);

/** An empty address means the frontend and engine share an origin. Only loopback hosts are allowed. */
export function validateApiBase(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return "";
  let url: URL;
  try {
    url = new URL(trimmed);
  } catch {
    throw new ApiError("Enter a complete local engine address, such as http://127.0.0.1:8080.");
  }
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new ApiError("Use an HTTP or HTTPS engine address without a path, password, or query.");
  }
  if (!LOOPBACK_HOSTS.has(url.hostname.toLowerCase())) {
    throw new ApiError("Only loopback engine addresses (127.0.0.1, localhost, [::1]) are permitted.");
  }
  return url.origin;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    const options: RequestInit = { ...init };
    options.signal = init?.signal ?? AbortSignal.timeout(path === "/api/health" ? 8000 : 180000);
    if (init?.body) {
      const headers = new Headers(init.headers);
      headers.set("Content-Type", "application/json");
      options.headers = headers;
    }
    response = await fetch(apiUrl(path), options);
  } catch (error) {
    if (error instanceof Error && ["TimeoutError", "AbortError"].includes(error.name)) {
      throw new ApiError("The local engine took too long to respond. Check its status before retrying the inspection.");
    }
    throw new ApiError("The local Xflash engine could not be reached. Start Xflash locally, then try again.");
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    throw new ApiError(
      "The local Xflash engine returned an unexpected response. Open this frontend from the Xflash local server.",
      response.status,
    );
  }
  let data: { error?: string } & T;
  try {
    data = (await response.json()) as { error?: string } & T;
  } catch {
    throw new ApiError("The engine returned unreadable JSON. Check the engine version and try again.", response.status);
  }
  if (!response.ok) throw new ApiError(data.error || `Xflash request failed (${response.status}).`, response.status);
  return data;
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });

/** Accept older flat probes alongside the shared inventory format. */
export function normalizeProbe(raw: Snapshot): Snapshot {
  if (raw.system) return raw;
  return {
    ...raw,
    system: typeof raw["model"] === "string" && raw["model"].trim() ? { model: raw["model"] } : {},
    cpu: typeof raw.cpu === "string" ? { model: raw.cpu } : raw.cpu ?? {},
    memory: typeof raw["ram_gib"] === "number" ? { total_gib: raw["ram_gib"] } : {},
    storage: typeof raw["storage_gb"] === "number" ? { total_capacity_gb: raw["storage_gb"] } : {},
    display: typeof raw.display === "string" ? { resolution: raw.display } : raw.display ?? {},
  };
}

export const xflashApi = {
  health: () => request<Health>("/api/health"),
  probe: async () => normalizeProbe(await request<Snapshot>("/api/probe")),
  inspectLive: (claims: Claims, operatorNotes?: string) =>
    post<Session>("/api/inspect/live", { claims, operator_notes: operatorNotes || "" }),
  inspectSnapshot: (snapshot: Snapshot, operatorNotes?: string) =>
    post<Session>("/api/inspect/snapshot", { snapshot, operator_notes: operatorNotes || "" }),
  parseListing: (text: string) => post<{ claims: ParsedListing }>("/api/parse-listing", { text }),
  bargainingAdvice: (payload: {
    findings: Finding[];
    ram_match: boolean | null;
    storage_match: boolean | null;
    battery_wear_pct: number | null;
    thermal_throttling: boolean | null;
    media_errors: number | null;
    asking_price: number | null;
  }) => post<BargainingAdvice>("/api/bargaining-advice", payload),
  sessions: () => request<{ sessions: SessionSummary[] }>("/api/sessions"),
  session: (id: string) => request<Session>(`/api/sessions/${encodeURIComponent(id)}`),
  deleteSession: (id: string) =>
    request<{ success: boolean; id: string }>(`/api/sessions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  recordManual: (id: string, checkName: string, status: string, notes?: string) =>
    post<{ manual_checks: Record<string, ManualCheck> }>(`/api/sessions/${encodeURIComponent(id)}/manual`, {
      check_name: checkName,
      status,
      notes: notes || "",
    }),
  exportPortable: (id: string) => post<PortableExport>("/api/export/portable", { session_id: id }),
  ports: () => request<PortsData>("/api/ports"),
  network: () => request<NetworkData>("/api/network"),
  systemExtended: () => request<SystemExtended>("/api/system/extended"),
  fans: () => request<FanTelemetry>("/api/fans"),
  fanProfiles: () => request<FanProfiles>("/api/fan/profiles"),
  setFanProfile: (profile: string, consent: boolean) => post<{ success: boolean; new_profile?: string; method?: string; error?: string }>("/api/fan/profile", { profile, consent }),
  cpuPulse: (duration: number, consent: boolean) => post<CpuPulseResult>("/api/benchmark/cpu-pulse", { duration, consent }),
};

export const exportUrl = (id: string, format: "html" | "json") =>
  apiUrl(`/api/export/${encodeURIComponent(id)}/${format}`);
