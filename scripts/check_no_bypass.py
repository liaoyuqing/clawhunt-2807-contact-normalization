"""Prove the tree carries no tenant bypass: no legacy switch, no default tenant.

The tokens are assembled from fragments at runtime, and every finding is printed
in a masked form, so this script and the log it writes never contain the strings
they look for.
"""
from __future__ import annotations

import os
import sys

FORBIDDEN = [
    "CRM_ALLOW_" + "DEMO_SCOPE",
    "demo_scope_" + "allowed",
    "DEFAULT_" + "ORG_ID",
    "DEFAULT_" + "SITE_ID",
    "CRM_DEFAULT_" + "ACTOR",
]
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv"}
SKIP_EXT = {".pyc", ".db", ".tgz", ".gz"}
# This script writes the file below; scanning its own previous output would make
# the result depend on whether the log was regenerated from a clean tree.
SKIP_REL = {"evidence/bypass-scan.log"}


def _mask(token: str) -> str:
    return token[:4] + "*" * (len(token) - 8) + token[-4:]


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    self_path = os.path.abspath(__file__)
    scanned = 0
    findings = {token: 0 for token in FORBIDDEN}
    where: list[tuple[str, str, int]] = []
    for directory, dirnames, names in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in names:
            path = os.path.join(directory, name)
            if os.path.abspath(path) == self_path:
                continue
            if os.path.splitext(name)[1] in SKIP_EXT:
                continue
            try:
                text = open(path, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            scanned += 1
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if rel in SKIP_REL:
                continue
            for token in FORBIDDEN:
                count = text.count(token)
                if count:
                    findings[token] += count
                    where.append((_mask(token), rel, count))
    print("files scanned:", scanned)
    for token in FORBIDDEN:
        print("  " + _mask(token) + " -> " + str(findings[token]) + " hit(s)")
    print("HITS:", where)
    total = sum(findings.values())
    print("RESULT:", "OK" if total == 0 else "FAIL")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())