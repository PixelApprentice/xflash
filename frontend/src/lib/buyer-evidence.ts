import type { Session } from "./xflash-api";

export const physicalChecks = [
  { id: "keyboard_response", title: "Keyboard response", description: "Check for sticking, ghosting, or dead switches.", section: "input" },
  { id: "display_pixels", title: "Pixels & backlight", description: "Look for dead pixels, bright spots, and edge bleed.", section: "screen" },
  { id: "trackpad_gestures", title: "Trackpad & clicks", description: "Test tracking, gestures, and both physical clicks.", section: "input" },
  { id: "ports_usb_display", title: "USB, video & charging", description: "Check every socket for data, power, and looseness.", section: "ports" },
  { id: "chassis_battery_swelling", title: "Chassis & battery swelling", description: "Inspect hinges, screws, gaps, and any trackpad bulge.", section: "safety" },
  { id: "webcam_mic", title: "Camera & microphones", description: "Check image tint, clarity, and recorded sound.", section: "audio" },
  { id: "speakers_audio", title: "Speakers & headphone jack", description: "Listen for crackle, imbalance, or distortion.", section: "audio" },
  { id: "fans_thermals", title: "Fan & cooling noise", description: "Listen for grinding, rattling, and excessive vibration.", section: "cooling" },
] as const;

export type PhysicalCheckId = (typeof physicalChecks)[number]["id"];

/** Counts only explicit engine outcomes; absent evidence is never a pass. */
export function buyerEvidence(session: Session) {
  const findings = session.report.findings ?? session.findings ?? [];
  const coverage = Object.values(session.report.coverage ?? session.coverage ?? {});
  const completed = physicalChecks.filter((check) =>
    ["passed", "failed", "not_applicable"].includes(session.manual_checks?.[check.id]?.status ?? ""),
  );
  const failed = physicalChecks.filter((check) => session.manual_checks?.[check.id]?.status === "failed");
  return {
    issues: findings.filter((f) => ["critical", "high", "warning"].includes(f.severity)),
    inconclusive: findings.filter((f) => f.severity === "inconclusive"),
    passed: coverage.filter((status) => status === "passed").length,
    unavailable: coverage.filter((status) => ["skipped", "inconclusive", "not_run", "not_tested"].includes(status)).length,
    total: coverage.length,
    completed: completed.length,
    failed,
    remaining: physicalChecks.length - completed.length,
    next: physicalChecks.find(
      (check) => !["passed", "failed", "not_applicable"].includes(session.manual_checks?.[check.id]?.status ?? ""),
    ),
  };
}
