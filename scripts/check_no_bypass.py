"""Prove the tree carries no tenant bypass: no legacy switch, no default tenant."""
from __future__ import annotations

import os
import sys

# Built from fragments so this file does not match its own patterns.
FORBIDDEN = [
    "CRM_ALLOW_" + "DEMO_SCOPE",
    "demo_scope_" + "allowed",
    "DEFAULT_" + "ORG_ID",
    "DEFAULT_" + "SITE_ID",
    "CRM_DEFAULT_" + "ACTOR",
]
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv"}
SKIP_EXT = {".pyc", ".db", ".tgz", ".gz"}


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    self_path = os.path.abspath(__file__)
    scanned = 0
    hits: list[tuple[str, str, int]] = []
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
            for token in FORBIDDEN:
                count = text.count(token)
                if count:
                    hits.append((token, rel, count))
    print("files scanned:", scanned)
    for token in FORBIDDEN:
        found = [h for h in hits if h[0] == token]
        print("  " + token + " -> " + str(sum(h[2] for h in found)) + " hit(s)")
    print("HITS:", hits)
    print("RESULT:", "OK" if not hits else "FAIL")
    return 0 if not hits else 1


if __name__ == "__main__":
    raise SystemExit(main())