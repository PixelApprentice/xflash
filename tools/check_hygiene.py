#!/usr/bin/env python3
"""Zero-dependency repository hygiene, unused-import, and stdlib-only auditor.

Combines AST-level checks modeled after Ruff (unused imports / unused locals),
deptry (zero third-party runtime imports inside `src/xflash/`), and repo layout
cleanliness checks using Python's standard library only.
"""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src" / "xflash"
SCAN_DIRS = (ROOT_DIR / "src", ROOT_DIR / "tools")
STDLIB_MODULES = getattr(sys, "stdlib_module_names", frozenset())

LEGACY_CLUTTER = (
    "start-aegis.bat",
    "start-aegis.manifest",
    "report.html",
    "report.json",
)


def _check_unused_imports(path: Path, tree: ast.AST, lines: list[str]) -> list[str]:
    if path.name == "__init__.py":
        return []
    imported: list[tuple[str, int]] = []
    used: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.append((alias.asname or alias.name.split(".")[0], node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name != "*":
                    imported.append((alias.asname or alias.name, node.lineno))
        elif isinstance(node, ast.Name):
            used.add(node.id)

    issues: list[str] = []
    for name, lineno in imported:
        if name.startswith("_"):
            continue
        src_line = lines[lineno - 1] if 1 <= lineno <= len(lines) else ""
        if "noqa" in src_line:
            continue
        if name not in used:
            issues.append(f"{path.relative_to(ROOT_DIR)}:{lineno}: unused import '{name}'")
    return issues


def _check_runtime_stdlib_only(path: Path, tree: ast.AST) -> list[str]:
    if not STDLIB_MODULES:
        return []
    issues: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name.split(".")[0]
                if mod not in STDLIB_MODULES and mod != "xflash":
                    issues.append(f"{path.relative_to(ROOT_DIR)}:{node.lineno}: non-stdlib runtime import '{mod}'")
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            mod = node.module.split(".")[0]
            if mod not in STDLIB_MODULES and mod != "xflash":
                issues.append(f"{path.relative_to(ROOT_DIR)}:{node.lineno}: non-stdlib runtime import '{mod}'")
    return issues


def _check_unused_locals(path: Path, tree: ast.AST) -> list[str]:
    issues: list[str] = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assigned: dict[str, int] = {}
        loaded: set[str] = set()
        for node in ast.walk(fn):
            if isinstance(node, ast.Name):
                if isinstance(node.ctx, ast.Store):
                    assigned.setdefault(node.id, node.lineno)
                elif isinstance(node.ctx, (ast.Load, ast.Del)):
                    loaded.add(node.id)
        for var, lineno in assigned.items():
            if var.startswith("_") or var in loaded:
                continue
            issues.append(f"{path.relative_to(ROOT_DIR)}:{lineno}: unused local variable '{var}' in {fn.name}()")
    return issues


def run_hygiene_checks() -> list[str]:
    issues: list[str] = []
    for scan_dir in SCAN_DIRS:
        for path in sorted(scan_dir.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            lines = text.splitlines()
            tree = ast.parse(text, str(path))
            issues.extend(_check_unused_imports(path, tree, lines))
            if scan_dir == ROOT_DIR / "src":
                issues.extend(_check_runtime_stdlib_only(path, tree))
                issues.extend(_check_unused_locals(path, tree))

    for stale in LEGACY_CLUTTER:
        if (ROOT_DIR / stale).exists():
            issues.append(f"stale root artifact present: {stale}")

    for stale_png in sorted(ROOT_DIR.glob("tab_*.png")):
        issues.append(f"stale root screenshot present: {stale_png.name}")

    npm_py = ROOT_DIR / "distribution" / "npm" / "python"
    if npm_py.exists():
        for pyc in npm_py.rglob("*.pyc"):
            issues.append(f"bytecode inside staged npm payload: {pyc.relative_to(ROOT_DIR)}")
    return issues


def main() -> int:
    issues = run_hygiene_checks()
    if issues:
        print(f"Hygiene check failed ({len(issues)} issue{'s' if len(issues) != 1 else ''}):", file=sys.stderr)
        for item in issues:
            print(f"  - {item}", file=sys.stderr)
        return 1
    py_count = sum(1 for d in SCAN_DIRS for _ in d.rglob("*.py"))
    print(f"OK: hygiene check passed across {py_count} Python files (0 unused imports/locals, 0 non-stdlib runtime deps).")
    return 0


if __name__ == "__main__":
    if os.name == "nt" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
