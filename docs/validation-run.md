# Xflash validation history

## Platform preview, 2026-12-16

Local development environment ran Arch Linux rolling on x86-64, kernel 7.3.8-arch1-1 and Python 3.14.10. The following checks passed.

| Check | Result |
|---|---|
| Python unittest discovery | 266 passed, including 13 browser tests with local loopback access |
| React tests and production build | 31 passed, TypeScript and Vite build succeeded. Vite reported a main JavaScript chunk over 500 kB before compression. |
| npm launcher | 9 passed with normal subprocess permissions. The sandbox had blocked stderr capture. |
| Static checks | Ruff, repository hygiene, POSIX shell syntax and Git whitespace checks passed. |
| Packaging | Wheel and source archive verified. The wheel, ZipApp and extracted USB kit returned the expected review state for the synthetic sample. The wheel's dashboard assets matched the current frontend build. |

The preview keeps the existing 3.1.0 package version. It is a local development build. No release was published. Windows, macOS and non-host Linux configurations were exercised with synthetic data. Hosted CI and native Windows and Mac launchers were not run here. The preview USB archive requires Python 3.10+ with SQLite.

An earlier run of the existing API consent regression reached the workload endpoint and attempted a profile write. The OS denied the write. The corrected endpoints require explicit consent. Final tests use simulated workload and profile operations and cannot establish cooling performance.

## Historical analysis-only prototype

Run performed in the artifact build environment on 2026-10-25.

### Results

- `PYTHONPATH=src python -m unittest discover -s tests -v`: **20 tests passed**.
- `python -m compileall -q src tests`: passed.
- CLI smoke test against `examples/sample_session.json`: JSON report generated, HTML report generated, HTML doctype verified.
- Sample report risk state: `review`.
- Sample findings: `BATTERY_CAPACITY_DEGRADATION`, `LOW_CYCLES_HIGH_DEGRADATION`, `STORAGE_MEDIA_ERRORS`.
- The sample's reported NVMe endurance usage is 8%, but the media-error counter is nonzero; the analyzer reports the error independently rather than collapsing storage health to the endurance percentage.
- Report output escapes HTML-special characters in untrusted session text.

### What these results do not establish

- No physical laptops were attached or tested.
- That prototype predated the current native adapters and guided checks.
- GitHub Actions configuration was added, but a remote CI workflow has not been run from this repository in the user's account.
- This is an analysis prototype, not a production-grade diagnostic or certified inspection tool.
