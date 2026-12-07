import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FindingCard } from "@/components/x/ui";
import { XflashProvider } from "@/lib/xflash";

const sampleFinding = {
  code: "BATTERY_CAPACITY_DEGRADATION",
  severity: "warning",
  component: "battery",
  title: "Battery capacity degradation merits review",
  details: "Full-charge capacity is 72.0% of design capacity.",
  recommended_action: "Ask whether the battery was replaced.",
  confidence: "medium",
  source: "linux-sysfs:/sys/class/power_supply/BAT0",
  evidence: { health_percent: 72.0 },
};

describe("Buyer vs Expert lens rendering", () => {
  it("shows buyer impact and hides rule codes in Buyer mode", async () => {
    window.localStorage.setItem("xflash-lens", "buyer");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(
      <XflashProvider>
        <FindingCard finding={sampleFinding} />
      </XflashProvider>,
    );
    await waitFor(() => expect(screen.getByText("Why it matters")).toBeInTheDocument());
    expect(screen.queryByText("BATTERY_CAPACITY_DEGRADATION")).not.toBeInTheDocument();
    expect(screen.queryByText("Evidence & source")).not.toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("exposes rule codes, confidence, and evidence toggle in Expert mode", async () => {
    window.localStorage.setItem("xflash-lens", "expert");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(
      <XflashProvider>
        <FindingCard finding={sampleFinding} />
      </XflashProvider>,
    );
    await waitFor(() => expect(screen.getByText("BATTERY_CAPACITY_DEGRADATION")).toBeInTheDocument());
    expect(screen.getByText("Evidence & source")).toBeInTheDocument();
    expect(screen.queryByText("Why it matters")).not.toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
