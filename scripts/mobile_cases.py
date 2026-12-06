"""Print the parameterized mobile table with expected outcomes (AC1).

Also asserts the AC1 coverage classes: spaces, hyphens, +86, 0086, 86 prefix,
landline, too-short and foreign number.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from crm.errors import MOBILE_INVALID  # noqa: E402
from crm.validation.contact import normalize_mobile  # noqa: E402
from tests.test_mobile_normalization import (  # noqa: E402
    AC1_EIGHT_CLASSES,
    MOBILE_CASES,
)


def main() -> int:
    print("total mobile cases: " + str(len(MOBILE_CASES)))
    print("")
    print("| # | class | input | expected | actual | result |")
    print("| --- | --- | --- | --- | --- | --- |")
    accepted = 0
    rejected = 0
    ok = True
    for index, (case_id, raw, expected) in enumerate(MOBILE_CASES, start=1):
        try:
            actual = normalize_mobile(raw)
            error = ""
        except Exception as exc:  # noqa: BLE001 - report the code
            actual = getattr(exc, "code", type(exc).__name__)
            error = "raised"
        if expected == MOBILE_INVALID:
            rejected += 1
            matched = actual == MOBILE_INVALID
        else:
            accepted += 1
            matched = actual == expected
        ok = ok and matched
        print(
            "| " + str(index)
            + " | " + case_id
            + " | " + repr(raw)
            + " | " + expected
            + " | " + actual
            + " | " + ("pass" if matched else "FAIL") + " |"
        )
    print("")
    print("accepted cases: " + str(accepted))
    print("rejected cases: " + str(rejected))
    print("")
    for required in AC1_EIGHT_CLASSES:
        hit = any(case_id.startswith(required) for case_id, _, _ in MOBILE_CASES)
        print("class " + required + ": " + ("covered" if hit else "MISSING"))
        ok = ok and hit
    print("")
    print("RESULT: " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
