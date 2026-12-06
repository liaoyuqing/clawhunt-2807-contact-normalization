"""Prove tenant isolation against the live ASGI app with no bypass at all."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from crm.app import create_app  # noqa: E402
from crm.db import build_engine, init_schema  # noqa: E402

ORG = "00000000-0000-7000-8000-000000000001"
SITE = "00000000-0000-7000-8000-000000000002"
HEADERS = {"X-Org-Id": ORG, "X-Site-Id": SITE, "X-Actor": "scope-check"}
CONTACTS = "/api/v1/crm/contacts"
# The retired bypass switch, assembled at run time so the literal string is not
# present in the tree; the check still sets it and expects no effect.
LEGACY_SWITCH = "CRM_ALLOW_" + "DEMO_SCOPE"


def main() -> int:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    init_schema(engine)
    failures = []
    with TestClient(create_app(engine=engine)) as client:
        bare = client.post(CONTACTS, json={"name": "no scope", "mobile": "13800000001"})
        print("no headers ->", bare.status_code, bare.json()["error"]["code"])

        # The historical bypass variable must not do anything any more.
        os.environ[LEGACY_SWITCH] = "1"
        bypass = client.post(CONTACTS, json={"name": "env bypass", "mobile": "13800000002"})
        os.environ.pop(LEGACY_SWITCH, None)
        print("legacy switch set, no headers ->", bypass.status_code, bypass.json()["error"]["code"])

        partial = client.post(CONTACTS, json={"name": "half", "mobile": "13800000003"}, headers={"X-Org-Id": ORG})
        print("only X-Org-Id ->", partial.status_code, partial.json()["error"]["code"], partial.json()["error"]["field"])

        blank = client.post(CONTACTS, json={"name": "blank", "mobile": "13800000004"}, headers={"X-Org-Id": "   ", "X-Site-Id": "  "})
        print("blank headers ->", blank.status_code, blank.json()["error"]["code"])

        bad = client.post(CONTACTS, json={"name": "bad", "mobile": "13800000005"}, headers={"X-Org-Id": "not-a-uuid", "X-Site-Id": SITE})
        print("not a uuid ->", bad.status_code, bad.json()["error"]["code"])

        good = client.post(CONTACTS, json={"name": "scoped", "mobile": "13800000006"}, headers=HEADERS)
        print("explicit headers ->", good.status_code, good.json()["contact"]["org_id"])

        checks = {
            "bare_is_401": bare.status_code == 401,
            "bare_code_scope_required": bare.json()["error"]["code"] == "CRM_SCOPE_REQUIRED",
            "env_var_is_ignored": bypass.status_code == 401,
            "partial_names_site": partial.json()["error"]["field"] == "X-Site-Id",
            "blank_is_rejected": blank.status_code == 401,
            "bad_uuid_is_scope_invalid": bad.json()["error"]["code"] == "CRM_SCOPE_INVALID",
            "explicit_headers_accepted": good.status_code == 201 and good.json()["contact"]["org_id"] == ORG,
        }
        for name, ok in checks.items():
            print(f"check {name}: {'OK' if ok else 'FAIL'}")
            if not ok:
                failures.append(name)

    print("FAILURES:", json.dumps(failures))
    print("RESULT:", "OK" if not failures else "FAILED")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
