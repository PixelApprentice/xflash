#!/usr/bin/env node
"use strict";

/**
 * Pure-stdlib Node.js launcher bridge for @pixelapprentice/xflash.
 *
 * Discovers a Python 3.10+ interpreter across Windows, Linux and macOS,
 * prepends the bundled `python/` payload to PYTHONPATH, and executes
 * `python -m xflash <args>` with inherited stdio so ANSI colors and
 * interactive TUI keystrokes pass through natively.
 */

const { spawn, spawnSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const MIN_PYTHON = [3, 10];
const VERSION_CHECK_CODE = "import sys, sqlite3; print(f'{sys.version_info[0]}.{sys.version_info[1]}')";

function resolvePythonPayloadDir() {
  const bundled = path.resolve(__dirname, "..", "python");
  if (fs.existsSync(path.join(bundled, "xflash", "__init__.py"))) {
    return bundled;
  }
  const repoSrc = path.resolve(__dirname, "..", "..", "..", "src");
  if (fs.existsSync(path.join(repoSrc, "xflash", "__init__.py"))) {
    return repoSrc;
  }
  return bundled;
}

function getPythonCandidates() {
  const candidates = [];

  if (process.env.XFLASH_PYTHON) {
    candidates.push({ cmd: process.env.XFLASH_PYTHON, prefixArgs: [] });
  }

  if (process.platform === "win32") {
    candidates.push(
      { cmd: "py", prefixArgs: ["-3"] },
      { cmd: "python3", prefixArgs: [] },
      { cmd: "python", prefixArgs: [] }
    );
    const localAppData = process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local");
    const programFiles = process.env.ProgramFiles || "C:\\Program Files";
    for (const ver of ["314", "313", "312", "311", "310"]) {
      candidates.push(
        { cmd: path.join(localAppData, "Programs", "Python", `Python${ver}`, "python.exe"), prefixArgs: [] },
        { cmd: path.join(programFiles, `Python${ver}`, "python.exe"), prefixArgs: [] }
      );
    }
  } else {
    // Support both default `python3` and side-by-side versioned binaries on LTS distros (Debian/Ubuntu/RHEL).
    candidates.push(
      { cmd: "python3", prefixArgs: [] },
      { cmd: "python3.14", prefixArgs: [] },
      { cmd: "python3.13", prefixArgs: [] },
      { cmd: "python3.12", prefixArgs: [] },
      { cmd: "python3.11", prefixArgs: [] },
      { cmd: "python3.10", prefixArgs: [] },
      { cmd: "python", prefixArgs: [] }
    );
  }

  return candidates;
}

function meetsMinVersion(verText) {
  const match = /^(\d+)\.(\d+)/.exec((verText || "").trim());
  if (!match) return false;
  const major = Number(match[1]);
  const minor = Number(match[2]);
  return major > MIN_PYTHON[0] || (major === MIN_PYTHON[0] && minor >= MIN_PYTHON[1]);
}

function findPython() {
  for (const cand of getPythonCandidates()) {
    try {
      const probe = spawnSync(cand.cmd, [...cand.prefixArgs, "-c", VERSION_CHECK_CODE], {
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
        windowsHide: true,
        timeout: 4000,
      });
      if (probe.status === 0 && meetsMinVersion(probe.stdout)) {
        return cand;
      }
    } catch (_err) {
      // Try next candidate
    }
  }
  return null;
}

function printMissingPythonError() {
  const msg = [
    "xflash error: Python 3.10+ was not found on this machine.",
    "",
    "Xflash runs 100% offline using your local Python 3.10+ interpreter (zero pip installs).",
    "To fix this, choose either option:",
    "  1. Install Python 3.10+: https://www.python.org/downloads/",
    "     - Windows: winget install Python.Python.3.12 (ensure PATH is enabled)",
    "     - Linux:   sudo apt install python3  (or dnf/pacman/apk for your distro)",
    "     - macOS:   select a Python 3.10+ installation with SQLite using XFLASH_PYTHON",
    "  2. For Windows or Linux x86-64, check standalone releases at:",
    "     https://github.com/PixelApprentice/xflash/releases",
    "",
  ].join("\n");
  process.stderr.write(msg);
}

function main() {
  const py = findPython();
  if (!py) {
    printMissingPythonError();
    process.exitCode = 127;
    return;
  }

  const payloadDir = resolvePythonPayloadDir();
  const env = Object.assign({}, process.env);
  env.PYTHONPATH = env.PYTHONPATH ? `${payloadDir}${path.delimiter}${env.PYTHONPATH}` : payloadDir;
  env.PYTHONUTF8 = env.PYTHONUTF8 || "1";
  env.PYTHONIOENCODING = env.PYTHONIOENCODING || "utf-8";
  env.PYTHONDONTWRITEBYTECODE = env.PYTHONDONTWRITEBYTECODE || "1";

  const userArgs = process.argv.slice(2);
  const child = spawn(py.cmd, [...py.prefixArgs, "-m", "xflash", ...userArgs], {
    stdio: "inherit",
    env,
  });

  const forwardSignal = (sig) => {
    if (!child.killed) {
      try {
        child.kill(sig);
      } catch (_err) {
        // Child may already have exited
      }
    }
  };

  process.on("SIGINT", () => forwardSignal("SIGINT"));
  process.on("SIGTERM", () => forwardSignal("SIGTERM"));

  child.on("error", (err) => {
    process.stderr.write(`xflash error: failed to launch Python (${err.message})\n`);
    process.exit(1);
  });

  child.on("exit", (code, signal) => {
    if (signal) {
      process.exit(128);
    }
    process.exit(code === null ? 1 : code);
  });
}

if (require.main === module) {
  main();
}

module.exports = {
  findPython,
  getPythonCandidates,
  meetsMinVersion,
  resolvePythonPayloadDir,
};
