#!/usr/bin/env node
"use strict";

/**
 * Automated tests for @pixelapprentice/xflash Node.js launcher bridge.
 * Compatible with Node >= 16 (uses only built-in assert, fs, os, path, child_process).
 */

const assert = require("assert");
const { spawnSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const NPM_DIR = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(NPM_DIR, "..", "..");
const BIN_PATH = path.join(NPM_DIR, "bin", "xflash.js");
const SAMPLE_JSON = path.join(REPO_ROOT, "examples", "sample_session.json");

const {
  getPythonCandidates,
  meetsMinVersion,
  resolvePythonPayloadDir,
} = require("../bin/xflash.js");

const tests = [];
function test(name, fn) {
  tests.push({ name, fn });
}

function runBridge(args, opts = {}) {
  return spawnSync(process.execPath, [BIN_PATH, ...args], {
    cwd: opts.cwd || NPM_DIR,
    env: opts.env || process.env,
    encoding: "utf8",
    timeout: 15000,
  });
}

test("meetsMinVersion checks Python 3.10+ threshold accurately", () => {
  assert.strictEqual(meetsMinVersion("3.10"), true);
  assert.strictEqual(meetsMinVersion("3.11\n"), true);
  assert.strictEqual(meetsMinVersion("3.14"), true);
  assert.strictEqual(meetsMinVersion("4.0"), true);
  assert.strictEqual(meetsMinVersion("3.9"), false);
  assert.strictEqual(meetsMinVersion("2.7"), false);
  assert.strictEqual(meetsMinVersion(""), false);
});

test("resolvePythonPayloadDir points to bundled python/ or repo src/", () => {
  const payload = resolvePythonPayloadDir();
  assert.ok(fs.existsSync(path.join(payload, "xflash", "__init__.py")), `missing xflash in ${payload}`);
});

test("getPythonCandidates includes expected interpreter probes", () => {
  const candidates = getPythonCandidates();
  assert.ok(Array.isArray(candidates) && candidates.length >= 2);
  assert.ok(candidates.some((c) => c.cmd.includes("python")));
  if (process.platform !== "win32") {
    assert.ok(candidates.some((c) => c.cmd === "python3.12"));
  }
});

test("node bin/xflash.js --help and --version exit 0", () => {
  const help = runBridge(["--help"]);
  assert.strictEqual(help.status, 0, help.stderr);
  assert.ok(help.stdout.toLowerCase().includes("xflash"));

  const ver = runBridge(["--version"]);
  assert.strictEqual(ver.status, 0, ver.stderr);
  assert.ok(ver.stdout.toLowerCase().includes("xflash"));
});

test("node bin/xflash.js tui --once help and rules pass through cleanly", () => {
  const help = runBridge(["tui", "--once", "help", "--no-color", "--ascii", "--width", "120", "--height", "36"]);
  assert.strictEqual(help.status, 0, help.stderr);
  assert.ok(help.stdout.includes("Keys"));

  const rules = runBridge(["tui", SAMPLE_JSON, "--once", "rules", "--no-color", "--ascii", "--width", "120", "--height", "36"]);
  assert.strictEqual(rules.status, 0, rules.stderr);
  assert.ok(rules.stdout.includes("RULES"));
  assert.strictEqual(rules.stdout.trimEnd().split("\n").length, 36);
});

test("node bin/xflash.js scan --format json produces valid JSON output", () => {
  const res = runBridge(["scan", SAMPLE_JSON, "--format", "json"]);
  assert.ok(res.status === 0 || res.status === 1, `unexpected exit ${res.status}: ${res.stderr}`);
  const parsed = JSON.parse(res.stdout);
  assert.ok("risk_state" in parsed);
  assert.ok(Array.isArray(parsed.findings));
});

test("non-zero exit codes propagate cleanly from Python CLI", () => {
  const res = runBridge(["analyze", "/definitely/missing/xflash_snapshot.json"]);
  assert.strictEqual(res.status, 2);
  assert.ok(res.stderr.toLowerCase().includes("unable to read"));
});

test("missing Python 3.10+ reports actionable error and exits 127", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "xflash-no-py-"));
  try {
    const cleanEnv = Object.assign({}, process.env, {
      PATH: tmpDir,
      HOME: tmpDir,
      LOCALAPPDATA: tmpDir,
      ProgramFiles: tmpDir,
    });
    delete cleanEnv.XFLASH_PYTHON;

    // On POSIX, spawnSync with node executable itself still works since we pass process.execPath directly.
    const res = runBridge(["--version"], { env: cleanEnv });
    if (process.platform !== "win32") {
      assert.strictEqual(res.status, 127);
      assert.ok(res.stderr.includes("Python 3.10+"));
      assert.ok(res.stderr.includes("https://github.com/PixelApprentice/xflash/releases"));
    } else {
      // On Windows, standard OS paths may still be reachable; ensure it either runs or gives clean error.
      assert.ok(res.status === 0 || res.status === 127);
    }
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("global bin symlink resolves bundled python payload", () => {
  if (process.platform === "win32") {
    return; // Symlink creation requires elevated privileges on Windows
  }
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "xflash-link-"));
  try {
    const linkPath = path.join(tmpDir, "xflash");
    fs.symlinkSync(BIN_PATH, linkPath);
    const res = spawnSync(linkPath, ["--version"], {
      cwd: tmpDir,
      env: process.env,
      encoding: "utf8",
      timeout: 15000,
    });
    assert.strictEqual(res.status, 0, res.stderr);
    assert.ok(res.stdout.toLowerCase().includes("xflash"));
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

let passed = 0;
let failed = 0;
for (const { name, fn } of tests) {
  try {
    fn();
    console.log(`ok - ${name}`);
    passed += 1;
  } catch (err) {
    console.error(`FAIL - ${name}`);
    console.error(err && err.stack ? err.stack : err);
    failed += 1;
  }
}

console.log(`\n${passed + failed} tests: ${passed} passed, ${failed} failed`);
if (failed > 0) {
  process.exit(1);
}
