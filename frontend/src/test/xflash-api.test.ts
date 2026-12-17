import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, exportUrl, validateApiBase, xflashApi } from "@/lib/xflash-api";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockImplementation(() =>
    Promise.resolve(
      new Response(JSON.stringify({ id: "inspection", snapshot: {}, report: {} }), {
        headers: { "Content-Type": "application/json" },
      }),
    ),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Original Xflash REST contracts", () => {
  it("accepts loopback engine origins and rejects external origins, credentials, and paths", () => {
    expect(validateApiBase(" ")).toBe("");
    expect(validateApiBase(" http://127.0.0.1:8080/ ")).toBe("http://127.0.0.1:8080");
    expect(validateApiBase("http://localhost:8080")).toBe("http://localhost:8080");
    expect(validateApiBase("http://[::1]:8080")).toBe("http://[::1]:8080");
    expect(() => validateApiBase("https://evil.example.com")).toThrow(ApiError);
    expect(() => validateApiBase("http://user:password@127.0.0.1:8080")).toThrow(ApiError);
    expect(() => validateApiBase("http://127.0.0.1:8080/api")).toThrow(ApiError);
  });

  it("reports invalid JSON as a connection error", async () => {
    fetchMock.mockResolvedValue(new Response("broken", { headers: { "Content-Type": "application/json" } }));
    await expect(xflashApi.health()).rejects.toBeInstanceOf(ApiError);
  });

  it("sends listing claims and notes to the live inspection endpoint", async () => {
    await xflashApi.inspectLive({ ram_gib: 16, storage_capacity_gb: 512 }, "Seller visit");
    const call = fetchMock.mock.calls[0];
    expect(call?.[0]).toBe("/api/inspect/live");
    expect(call?.[1]?.method).toBe("POST");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      claims: { ram_gib: 16, storage_capacity_gb: 512 },
      operator_notes: "Seller visit",
    });
    expect(new Headers(call?.[1]?.headers).get("Content-Type")).toBe("application/json");
  });

  it("calls parse-listing, bargaining-advice, and system/extended endpoints", async () => {
    await xflashApi.parseListing("ThinkPad T14 16GB RAM 512GB SSD $450");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/parse-listing");

    await xflashApi.bargainingAdvice({
      findings: [],
      ram_match: null,
      storage_match: null,
      battery_wear_pct: 28,
      thermal_throttling: null,
      media_errors: null,
      asking_price: 450,
    });
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/bargaining-advice");

    await xflashApi.systemExtended();
    expect(fetchMock.mock.calls[2]?.[0]).toBe("/api/system/extended");
  });

  it("sends manual checks to the encoded inspection endpoint", async () => {
    await xflashApi.recordManual("id/one", "keyboard_response", "passed", "All keys respond");
    const call = fetchMock.mock.calls[0];
    expect(call?.[0]).toBe("/api/sessions/id%2Fone/manual");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      check_name: "keyboard_response",
      status: "passed",
      notes: "All keys respond",
    });
  });

  it("rejects unavailable hardware without falling back to a sample", async () => {
    fetchMock.mockRejectedValue(new TypeError("Network unavailable"));
    await expect(xflashApi.inspectLive({})).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("rejects HTML rather than treating a static page as JSON", async () => {
    fetchMock.mockResolvedValue(new Response("<html></html>", { headers: { "Content-Type": "text/html" } }));
    await expect(xflashApi.health()).rejects.toBeInstanceOf(ApiError);
  });

  it("retains original export paths and configured engine address", () => {
    window.localStorage.setItem("xflash-api-base", "http://127.0.0.1:8080/");
    expect(exportUrl("id/one", "html")).toBe("http://127.0.0.1:8080/api/export/id%2Fone/html");
    expect(exportUrl("id/one", "json")).toBe("http://127.0.0.1:8080/api/export/id%2Fone/json");
  });
});

it("passes explicit consent separately for each controlled operation", async () => {
  await xflashApi.cpuPulse(5, true);
  await xflashApi.setFanProfile("balanced", true);
  expect(fetchMock.mock.calls.map((call) => JSON.parse(String(call[1]?.body)))).toEqual([
    { duration: 5, consent: true },
    { profile: "balanced", consent: true },
  ]);
});
