import { describe, expect, it } from "vitest";
import { buyerEvidence } from "@/lib/buyer-evidence";
import type { Session } from "@/lib/xflash-api";

describe("Buyer evidence stays honest", () => {
  it("does not treat missing checks as passes", () => {
    expect(buyerEvidence({ id: "empty", snapshot: {}, report: {} })).toMatchObject({
      passed: 0,
      total: 0,
      completed: 0,
      remaining: 8,
    });
  });

  it("keeps unavailable automatic evidence separate from passed checks", () => {
    const session: Session = {
      id: "real",
      snapshot: {},
      report: {
        coverage: {
          battery: "passed",
          wear: "inconclusive",
          self_test: "not_run",
          cycles: "skipped",
          integrity: "high",
        },
      },
    };
    expect(buyerEvidence(session)).toMatchObject({ passed: 1, unavailable: 3, total: 5 });
  });

  it("records failures and exclusions as outcomes, not successful checks", () => {
    const session: Session = {
      id: "real",
      snapshot: {},
      report: {},
      manual_checks: {
        keyboard_response: { status: "failed" },
        display_pixels: { status: "not_applicable" },
        trackpad_gestures: { status: "not_tested" },
      },
    };
    const summary = buyerEvidence(session);
    expect(summary.completed).toBe(2);
    expect(summary.remaining).toBe(6);
    expect(summary.failed.map((check) => check.id)).toEqual(["keyboard_response"]);
    expect(summary.next?.id).toBe("trackpad_gestures");
  });
});
