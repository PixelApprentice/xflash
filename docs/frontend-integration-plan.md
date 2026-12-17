# Frontend integration and workflow plan

Status: implementation baseline reviewed on 2026-12-14. The supplied design source was `PixelApprentice/xflash-reimagined`, commit `f44a694b8c308b3e56114c619463c6e0363d9fba`. This is a source comparison, not a physical-device validation.

## Architecture decision

Retain the existing Xflash React/Vite frontend and local Python HTTP engine. Port only reviewed presentation, interaction, and test improvements from the reimagined project. Do not replace the offline static application with its server-rendering template or copy its generator configuration.

The existing implementation already contains working live/snapshot collection, local persistence, Buyer/Expert views, interactive physical-test studios, manual outcomes, JSON/HTML reports, and TUI synchronization. It is not a blank frontend integration.

## Take / adapt / do not take

| Source | Decision | Reason |
| --- | --- | --- |
| Buyer/Expert information hierarchy and compact summaries | Adapt | Keep one shared evidence model; do not render separate mock verdicts. |
| Buyer workflow regression tests | Take and extend | Preserve seller claims when hardware is detected; save notes only on explicit actions. |
| Local design tokens, control states, responsive layouts | Adapt selectively | Prefer native controls and offline system fonts; test keyboard, contrast, and narrow layouts. |
| Radix/shadcn-style primitives | Use only when needed | These are general open-source patterns, not Lovable telemetry. Audit each dependency license. |
| `.lovable/`, project IDs, editor metadata, Lovable README | Exclude | Generator/service traces have no runtime value. |
| `lovable-error-reporting.ts`, global error hooks, external capture | Exclude | Local-only diagnostics must not forward customer/session details. |
| `@lovable.dev/vite-tanstack-config`, Lovable SSR middleware | Exclude | Keep standard Vite and the existing Python loopback server. |
| TanStack Start, Nitro, `src/server.ts`, generated route tree | Exclude | Unnecessary server/runtime complexity and dependency duplication. |
| Google Fonts and other remote assets | Exclude | No remote requests or third-party font dependencies in the default path. |
| `DesignSection`, `ScreenFrame`, static design HTML, gallery | Exclude | Iframes are pictures of a UI, not a working diagnostic workflow. |
| Unused shadcn components, charts, form, carousel, authentication libraries | Exclude | Reduce dependencies and attack surface; add only with a demonstrated need. |
| Hardware readings and demo design content | Exclude | Hardware evidence must come from the engine or explicitly imported fixture data. |

The audited Xflash source and prebuilt frontend had no Lovable package, metadata, reporting hook, or remote font import before this migration. Do not copy those traces into it. A later final audit must include source, lockfiles, generated assets, HTML, and configuration; absence of the word “Lovable” alone is not proof of no external requests.

## Improved buyer workflow

1. **Prepare:** connect to the local engine, enter optional listing claims, and confirm the owner/operator authorized read-only inspection. Auto-detect populates observed hardware, never seller claims.
2. **Collect:** explicitly run read-only collection. Show busy/error/disconnected states without pretending a scan happened. Imported snapshots remain visibly imported/synthetic where known.
3. **Review evidence:** show findings, source limitations, coverage, and claim comparisons. Unavailable, unclaimed, unsupported, and not-run are not passes. No universal score.
4. **Complete physical checks:** provide a next-check action and persist pass/fail/not-applicable/not-tested outcomes and notes. A completed tool is not automatically a passing component.
5. **Discuss:** base negotiation prompts only on actual findings and measured discrepancies. Do not predict imminent failure, prescribe repairs, invent local prices, or say “safe to buy.” Show an insufficient-evidence state where appropriate.
6. **Finish:** review redacted local HTML/JSON reports and inspection limitations. Deleting history and changing hardware profiles remain explicit actions. Controlled stress requires separate consent.
7. **Repeat:** start a new inspection intentionally so a previous session and its manual outcomes cannot silently contaminate the next laptop.

Expert mode exposes raw telemetry, source information, rule identifiers, and coverage without changing the underlying findings. Future dual-view comparison must preserve collection source/time and must not declare either snapshot universally authoritative.

## Delivery phases

- **Phase 1 — safety and integration baseline:** evidence-safe negotiation inputs/results; owner-authorization UI; preserve API compatibility where practical; add missing-data and workflow tests; rebuild static assets.
- **Phase 2 — workflow polish:** improve progressive disclosure, next actions, empty/error states, new-inspection behavior, and narrow-screen operation using shared components rather than iframe screens.
- **Phase 3 — accessibility and offline verification:** keyboard/focus checks, reduced motion, readable status labels, report redaction checks, and no-network browser assertions.
- **Phase 4 — hardware validation:** record Linux, Windows and macOS device/OS validation separately. Mocked collectors and fixture tests do not establish physical-device support.

## Current verification limits

Frontend unit tests and production compilation can be run locally. Python tests require `PYTHONPATH=src` when the package is not installed. Playwright is not installed in the current environment, so browser claims must not be inferred from Vitest/jsdom alone. Existing unrelated working-tree changes must be preserved and reviewed separately.

## Prior-art boundary

This frontend work does not establish that a separate laptop-diagnostic implementation is preferable to contributing to the MIT-licensed `dailybarid/hwcheck`. The documented differentiation hypothesis remains dual-view evidence reconciliation, explicit provenance/coverage, and hardware-validated conservative rules—not merely a redesigned dashboard.
