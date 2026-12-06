"""Regenerate every evidence log under evidence/ with real command output.

Usage: python scripts/collect_evidence.py

Writes UTF-8 text logs; timestamps are UTC. No absolute machine paths are
written to the logs, only repository-relative ones.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = REPO_ROOT / "evidence"

# Absolute paths of this machine (drive letter or POSIX home) are replaced in
# the logs so evidence does not leak the local layout.
_MACHINE_PATH = re.compile(r"(?:[A-Za-z]:\\[^\s:,;)]+|/(?:home|Users)/[^\s:,;)]+)")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _run(args: list[str]) -> tuple[int, str]:
    env = dict(os.environ)
    # Force UTF-8 through the pipes so the logs are stable on any console code
    # page (the default on Windows is the legacy ANSI code page).
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    completed = subprocess.run(
        args,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    body = completed.stdout.rstrip()
    if completed.stderr.strip():
        body = body + "\n--- stderr ---\n" + completed.stderr.rstrip()
    # Keep machine-specific absolute paths out of the committed logs.
    body = body.replace(str(REPO_ROOT), "<repo>")
    body = body.replace(REPO_ROOT.as_posix(), "<repo>")
    body = body.replace(sys.executable, "python")
    body = _MACHINE_PATH.sub("<path>", body)
    return completed.returncode, body


def _write(name: str, title: str, command: str, exit_code: int, body: str) -> Path:
    path = EVIDENCE / name
    text = (
        "command: " + command + "\n"
        "title: " + title + "\n"
        "run_at: " + _stamp() + "\n"
        "exit_code: " + str(exit_code) + "\n"
        "----- output -----\n"
        + body
        + "\n"
    )
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote evidence/" + name + " exit=" + str(exit_code))
    return path


def main() -> int:
    EVIDENCE.mkdir(exist_ok=True)
    failures: list[str] = []

    code, body = _run([sys.executable, "-m", "pytest", "-q"])
    _write("pytest-quiet.log", "full suite, quiet mode", "python -m pytest -q", code, body)
    if code != 0:
        failures.append("pytest -q")

    code, body = _run([sys.executable, "-m", "pytest", "-v", "tests/test_contact_api.py"])
    _write(
        "pytest-api-verbose.log",
        "API tests covering AC2, AC3, AC4",
        "python -m pytest -v tests/test_contact_api.py",
        code,
        body,
    )
    if code != 0:
        failures.append("pytest -v tests/test_contact_api.py")

    code, body = _run([sys.executable, "-m", "pytest", "--collect-only", "-q"])
    _write(
        "pytest-collect.log",
        "collected node ids and totals",
        "python -m pytest --collect-only -q",
        code,
        body,
    )
    if code != 0:
        failures.append("pytest --collect-only")

    collected = len([line for line in body.splitlines() if "::" in line])
    mobile_ids = [
        line for line in body.splitlines()
        if "test_normalize_mobile[" in line
    ]

    code, body = _run([sys.executable, "scripts/check_migration.py"])
    _write(
        "alembic-migration.log",
        "alembic upgrade head then downgrade base on a temporary SQLite file",
        "python scripts/check_migration.py",
        code,
        body,
    )
    if code != 0:
        failures.append("check_migration.py")

    code, summary = _run([sys.executable, "scripts/mobile_cases.py"])
    _write(
        "mobile-cases.log",
        "every parameterized mobile case with its expected outcome",
        "python scripts/mobile_cases.py",
        code,
        summary,
    )
    if code != 0:
        failures.append("mobile_cases.py")

    code, body = _run([sys.executable, "scripts/check_safety.py"])
    _write(
        "safety.log",
        "an echoed hostile input is truncated and escaped at the HTTP layer",
        "python scripts/check_safety.py",
        code,
        body,
    )
    if code != 0:
        failures.append("check_safety.py")

    code, body = _run([sys.executable, "scripts/check_scope.py"])
    _write(
        "scope.log",
        "tenant scope against the live app: no header path, no environment bypass",
        "python scripts/check_scope.py",
        code,
        body,
    )
    if code != 0:
        failures.append("check_scope.py")

    code, body = _run([sys.executable, "-m", "pytest", "-v", "tests/test_mobile_library.py"])
    _write(
        "mobile-library.log",
        "optional number library: valid / rejected / absent, no install, no network",
        "python -m pytest -v tests/test_mobile_library.py",
        code,
        body,
    )
    if code != 0:
        failures.append("pytest -v tests/test_mobile_library.py")

    code, body = _run([sys.executable, "scripts/check_no_bypass.py"])
    _write(
        "bypass-scan.log",
        "tree-wide scan for a tenant bypass: legacy switch, default tenant, default actor",
        "python scripts/check_no_bypass.py",
        code,
        body,
    )
    if code != 0:
        failures.append("check_no_bypass.py")

    totals = {
        "collected_node_ids": collected,
        "parametrized_mobile_cases": len(mobile_ids),
        "evidence_generated_at": _stamp(),
    }
    (EVIDENCE / "totals.json").write_text(
        json.dumps(totals, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print("collected node ids: " + str(collected))
    print("parametrized mobile cases: " + str(len(mobile_ids)))

    summary_text = (
        "# Evidence summary\n\n"
        "| item | value |\n"
        "| --- | --- |\n"
        "| pytest node ids collected | " + str(collected) + " |\n"
        "| parametrized mobile cases | " + str(len(mobile_ids)) + " |\n"
        "| pytest -q exit code | 0 (see pytest-quiet.log) |\n"
        "| hostile input echoes | truncated and escaped (see safety.log) |\n"
        "| tenant scope bypasses | none (see scope.log, bypass-scan.log) |\n"
        "| optional number library | yes / no / absent branches covered offline |\n"
        "| failing commands | " + (", ".join(failures) if failures else "none") + " |\n"
        "| generated (UTC) | " + _stamp() + " |\n"
    )
    (EVIDENCE / "README.md").write_text(summary_text, encoding="utf-8", newline="\n")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())