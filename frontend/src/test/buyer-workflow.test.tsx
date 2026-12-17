import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Session, Snapshot } from "@/lib/xflash-api";

const context = vi.hoisted(() => ({
  lens: "buyer" as "buyer" | "expert",
  inspectionAuthorized: false,
  setInspectionAuthorized: vi.fn(),
  session: null as Session | null,
  probed: null as Snapshot | null,
  lastPulse: null,
  busy: null,
  engineState: "connected",
  health: null,
  probe: vi.fn(),
  inspectLive: vi.fn(),
  importSnapshot: vi.fn(),
  recordManual: vi.fn(),
  savePortable: vi.fn(),
  refreshHealth: vi.fn(),
}));

vi.mock("@/lib/xflash", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/xflash")>()),
  useXflash: () => context,
}));
vi.mock("@tanstack/react-router", () => ({
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
  useNavigate: () => vi.fn(),
  useRouterState: () => "/",
}));
import { AppShell } from "@/components/x/AppShell";
import { Diagnostics } from "@/components/x/Diagnostics";
import { BuyerProgress } from "@/components/x/BuyerReview";

beforeEach(() => {
  window.localStorage.clear();
  context.lens = "buyer";
  context.inspectionAuthorized = false;
  context.session = null;
  context.probed = null;
  vi.clearAllMocks();
  context.probe.mockResolvedValue({ system: { model: "Measured laptop" }, memory: { total_gib: 8 } });
  context.recordManual.mockResolvedValue(undefined);
});
afterEach(cleanup);

describe("Buyer workflow regressions", () => {
  it("advances the current step to physical checks after collection", () => {
    context.session = { id: "collected", snapshot: {}, report: { coverage: {} } };
    render(<BuyerProgress session={context.session} />);
    const progress = screen.getByRole("list", { name: "Purchase inspection progress" });
    expect(within(progress).getAllByRole("listitem")[0]).toHaveClass("complete");
    expect(within(progress).getAllByRole("listitem")[1]).toHaveClass("complete");
    expect(within(progress).getAllByRole("listitem")[1]).not.toHaveAttribute("aria-current");
    expect(within(progress).getAllByRole("listitem")[2]).toHaveAttribute("aria-current", "step");
  });

  it("keeps seller claims unchanged when detected hardware arrives", async () => {
    const view = render(<Diagnostics />);
    fireEvent.change(screen.getByLabelText("Listing model"), { target: { value: "Seller promised model" } });
    fireEvent.change(screen.getByLabelText("RAM (GiB)"), { target: { value: "16" } });
    fireEvent.click(screen.getByRole("button", { name: "Auto-detect specs" }));
    await waitFor(() => expect(context.probe).toHaveBeenCalledTimes(1));
    context.probed = { system: { model: "Measured laptop" }, memory: { total_gib: 8 } };
    view.rerender(<Diagnostics />);
    expect(screen.getByLabelText("Listing model")).toHaveValue("Seller promised model");
    expect(screen.getByLabelText("RAM (GiB)")).toHaveValue(16);
  });

  it("requires owner/operator authorization before read-only collection", async () => {
    const view = render(<Diagnostics />);
    expect(screen.getByRole("button", { name: "Check this laptop" })).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/authorized to inspect/i));
    expect(context.setInspectionAuthorized).toHaveBeenCalledWith(true);
    context.inspectionAuthorized = true;
    view.rerender(<Diagnostics />);
    fireEvent.click(screen.getByRole("button", { name: "Check this laptop" }));
    await waitFor(() => expect(context.inspectLive).toHaveBeenCalledTimes(1));
  });

  it("does not bypass authorization through the command palette", async () => {
    render(<AppShell><main id="main-content" /></AppShell>);
    fireEvent.click(screen.getAllByRole("button", { name: "Open command palette" })[0]!);
    const command = screen.getByRole("option", { name: "Run live hardware inspection" });
    expect(command).toBeDisabled();
    context.inspectionAuthorized = true;
    fireEvent.click(command);
    expect(context.inspectLive).not.toHaveBeenCalled();
  });

  it("saves the selected outcome with notes without an interfering blur request", async () => {
    context.session = { id: "live-session", snapshot: {}, report: { risk_state: "insufficient_data" } };
    render(<Diagnostics />);
    const heading = screen.getByRole("heading", { name: "Keyboard response" });
    const article = heading.closest("article");
    if (!article) throw new Error("Keyboard check missing");
    const check = within(article);
    const notes = check.getByRole("textbox", { name: "Notes for Keyboard response" });
    fireEvent.change(notes, { target: { value: "All keys respond" } });
    fireEvent.blur(notes);
    expect(context.recordManual).not.toHaveBeenCalled();
    fireEvent.click(check.getByRole("button", { name: /^Passed$/ }));
    await waitFor(() => expect(context.recordManual).toHaveBeenCalledWith("keyboard_response", "passed", "All keys respond"));
    expect(context.recordManual).toHaveBeenCalledTimes(1);
  });
});
