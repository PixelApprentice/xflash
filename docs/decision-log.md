# Architecture decision log

## ADR-0001 — Separate analysis from collection

**Status:** Accepted.  
**Decision:** Analysis functions accept structured snapshots and do not invoke OS commands/network.  
**Reason:** Determinism, fixture-driven development, easier cross-platform support and stronger safety/privacy boundaries.  
**Consequences:** Need a schema and adapter layer before broad live collection.

## ADR-0002 — Offline by default

**Status:** Accepted.  
**Decision:** Core analysis/reporting does not require the network; any reference sync is optional and separate.  
**Reason:** portable inspection, poor connectivity, buyer privacy and reduced external dependency risk.

## ADR-0003 — No single opaque laptop score

**Status:** Accepted.  
**Decision:** Findings are category-specific, evidence-backed and severity-ranked; incomplete coverage is visible.  
**Reason:** a high aggregate score can conceal one critical fault and creates false precision.

## ADR-0004 — Evaluate HWCheck before building live-USB duplicate

**Status:** Accepted (Independent clean-room implementation).  
**Decision:** Proceed as an independent, clean-room open-source project with focus on dual-view verification, listing claims reconciliation, and explicit per-test coverage states.  
**Reason:** Upstream code repository `dailybarid/hwcheck` is currently not publicly available on GitHub. Hardware Clinic is proprietary/non-commercial, and hw-probe is Linux-upload-centric. Laptop Buyer Kit provides a unique architecture: pure offline analysis, dual-view (native OS vs boot environment) reconciliation, seller claim verification against manufacturer references, and explicit non-binary coverage tracking.  
**Consequences:** Full responsibility for collector implementation, driver edge cases, and test harness across Linux, Windows, and macOS.

## ADR-0005 — Python standard-library analysis MVP

**Status:** Accepted for initial prototype.  
**Decision:** Keep first rule engine free of runtime packages; add schema validation and UI packages only when needed.  
**Reason:** easy local execution and deterministic unit testing.  
**Trade-off:** JSON Schema validation, richer UI and advanced test tooling remain follow-up work.

## ADR-0006 — Linux read-only collector architecture

**Status:** Proposed.  
**Decision:** Build the first live-hardware collector for Linux as a strictly read-only, non-destructive adapter using `/sys/class/power_supply`, `/sys/class/dmi/id`, `/proc/meminfo`, and safe subprocess execution of `smartctl --json=c -x` with fixed argument arrays, timeouts, output limits, and exit-code bitmask handling.  
**Reason:** Linux sysfs provides direct, standard access to battery and DMI telemetry without external binaries, while smartmontools provides reliable SATA/NVMe health data without raw ioctl reimplementation.  
**Safety & Access Gates:**
- Never execute shell strings (`shell=False` enforced).
- Maximum execution timeout (5.0s per command) and buffer cap.
- Graceful handling of unprivileged execution (document what fields require root rather than silently failing).
- Strictly read-only commands; no destructive disk commands, repair commands, or firmware updates.

## ADR-0007 — Single-table SQLite persistence (`sessions`)

**Status:** Accepted (`3.1.0`).  
**Decision:** Collapse SQLite persistence in `src/xflash/db.py` from five normalized tables (`sessions`, `claims`, `findings`, `coverage`, `manual_checks`) into a single `sessions` table that holds `snapshot_json`, `report_json`, and `manual_checks_json` alongside indexed summary columns, with automatic migration from legacy five-table databases.  
**Reason:** Every session read (`Database.get_session()`) previously executed five queries and duplicated JSON payloads already stored in `sessions.snapshot_json` and `sessions.report_json`. Single-table persistence eliminates redundant write amplification, simplifies schema lifecycle on portable USB drives, and reduces DB round-trips without changing the public `Database` API.  
**Consequences:** Pure analysis continues to serialize via JSON; category filtering operates in Python on deserialized session payloads. Any future multi-user query index should be evaluated against offline JSON size budgets before re-splitting tables.

## ADR-0008 — Zero-dependency AST hygiene gate & Windows/Linux OS scope (platform scope superseded by ADR-0009)

**Status:** Accepted (`3.1.0`).  
**Decision:** Keep runtime dependencies at zero in `pyproject.toml` (`dependencies = []`), exclude macOS from CI/release targets in favor of hardened Windows and Linux TUI/collector support, and enforce code hygiene via stdlib-only `tools/check_hygiene.py` (with `[tool.ruff]` settings in `pyproject.toml` for developers using Ruff/Vulture/deptry/deadcode locally).  
**Reason:** Portable buyer USB sticks and fresh CI environments benefit from zero third-party install requirements, single-entry launcher delegation (`xflash` -> `run.py`), and dead-import/stale-artifact checks that run identically with stock Python 3.10+.  
**Consequences:** Developers may optionally run `ruff`, `vulture`, `deptry`, or `deadcode` locally for deeper lint/dead-symbol analysis while CI remains air-gap friendly.

## ADR-0009 — Native inventory on Windows, Linux and macOS

Accepted 2026-12-16. Xflash uses the same snapshot and analysis path on each OS. Windows CIM and Linux kernel readers share concurrent section collection. Darwin uses one native System Information query per inventory. Unknown platforms return basic OS metadata with unsupported hardware fields. No Apple binary is bundled.

This extends the native inspection workflow identified in the [HWCheck comparison](prior-art.md) without building another live image. Keep each adapter independent of distribution-specific package managers. Preserve missing counters and controller-specific units, even when that reduces the number of completed checks. The CI matrix now includes macOS. Physical validation remains a separate release requirement.
