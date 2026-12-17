# Xflash platform matrix

Updated 2026-12-16. These are implementation targets. A fixture pass or a hosted CI runner cannot verify a laptop family. For a support claim, record an owner-authorized run with the device family, architecture, OS build, kernel, collector and tool versions in the [hardware validation plan](hardware-validation-plan.md).

| Target | What Xflash reads | Limits and evidence |
|---|---|---|
| Windows 10 and 11 | PowerShell CIM inventory, visible RAM, battery and ACPI fallbacks, drive sizes and available reliability counters | Synthetic Windows tests. Policy, drivers and storage controllers may restrict CIM. Windows wear and read/write counts remain separate from NVMe log fields. No automatic elevation. |
| Linux on x86, ARM and other architectures | Kernel procfs, sysfs, DMI or device tree, os-release, optional read-only storage queries | Linux development host and synthetic fixtures. The parser covers Debian/Ubuntu, Fedora, Arch, openSUSE and Alpine log formats. Other distributions use the same interfaces. Hidden mounts, containers, WSL, missing tools or unsupported drivers can leave gaps. |
| macOS on Intel and Apple silicon | System Information JSON for model, CPU or chip, memory, battery cycles and reported maximum capacity, plus OS version | Synthetic Intel and Apple silicon examples. Requires JSON support in system_profiler. No native disk health, fan, thermal, ports, GPU or display collection yet. |
| Other operating systems | Basic OS and architecture metadata, saved snapshot analysis | Hardware sections are unsupported. Xflash does not probe Linux paths on these systems. |

## Choosing a runtime

Use Python 3.10+ with SQLite for the common source path. Run `py -3 run.py scan` on Windows or `python3 run.py scan` on Linux and macOS. Use `tui --plain --ascii` in a limited terminal. Browser features depend on an installed browser and local permissions.

The release workflow builds Windows and Linux x86-64 executables. The portable POSIX launcher checks the OS, CPU, glibc loader and binary startup before selecting the Linux executable. Use Python on macOS, ARM, musl or older glibc hosts. A matching system Python is required if no compatible runtime is bundled. A USB kit runs inside the installed OS. It does not boot a separate OS.

## Reading results

- Linux MemTotal and Windows visible memory may exclude reserved RAM. The Mac parser interprets whole-number GB labels as GiB for comparison and retains the label. Other formats remain unavailable.
- macOS maximum capacity is a controller estimate. It cannot supply a design/full-charge pair in mWh. Capacity analysis stays inconclusive, even with a reported cycle count.
- Generic ACPI zones do not identify a CPU sensor. Without a usable CPU temperature, Xflash declines the optional workload. Temperature alone cannot verify throttling.
- Missing storage health counters cannot establish integrity. Check the drive with a device-specific read-only tool if permitted.
- No specific legacy Windows build, macOS version or Linux distribution is certified here. See [known limitations](known-limitations.md).
