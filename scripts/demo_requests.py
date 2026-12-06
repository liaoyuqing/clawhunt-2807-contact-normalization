"""The only manual demo entry point: explicit tenant headers, never a bypass.

Usage:

    export CRM_DEMO_BASE_URL=<scheme and host of a running instance>
    export CRM_DEMO_ORG_ID=<uuid of a company you created>
    export CRM_DEMO_SITE_ID=<uuid of the site>
    python scripts/demo_requests.py

All variables are required. When any one is missing the script exits with code
2 and prints what is missing - it deliberately has no default tenant and no
default address, so it can never turn into an implicit fallback. The scope
lives in this script only: the service under test still resolves the tenant
from the X-Org-Id and X-Site-Id request headers and rejects anything else
with 401.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

ENV_BASE = "CRM_DEMO_BASE_URL"
ENV_ORG = "CRM_DEMO_ORG_ID"
ENV_SITE = "CRM_DEMO_SITE_ID"
REQUIRED = (ENV_BASE, ENV_ORG, ENV_SITE)


def _config() -> tuple[str, dict[str, str]]:
    missing = [name for name in REQUIRED if not os.environ.get(name, "").strip()]
    if missing:
        print("missing environment variable(s): " + ", ".join(missing))
        print("this script has no default tenant or address; export all three and run it again")
        raise SystemExit(2)
    base = os.environ[ENV_BASE].strip().rstrip("/")
    headers = {
        "X-Org-Id": os.environ[ENV_ORG].strip(),
        "X-Site-Id": os.environ[ENV_SITE].strip(),
        "X-Actor": "manual-demo",
    }
    return base, headers


def _call(base: str, path: str, headers: dict[str, str], payload: dict | None) -> tuple[int, str]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(base + path, data=data, headers=dict(headers), method="POST" if data else "GET")
    if data:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")
    except urllib.error.URLError as exc:
        print("cannot reach the configured base url: " + str(exc.reason))
        print("start the API first with: python -m crm")
        raise SystemExit(3)


def main(argv: list[str]) -> int:
    base, headers = _config()
    print("headers: X-Org-Id / X-Site-Id / X-Actor (values not printed back)")

    status, body = _call(base, "/health", {}, None)
    print("GET /health ->", status, body.strip())

    status, body = _call(base, "/api/v1/crm/contacts", {}, {"name": "no scope", "mobile": "13800000001"})
    print("POST without headers ->", status, "expected 401 CRM_SCOPE_REQUIRED")

    status, body = _call(
        base,
        "/api/v1/crm/contacts",
        headers,
        {"name": "demo contact", "mobile": "+86 (138) 0000-0007", "email": "  Demo.Contact@Example.Test "},
    )
    print("POST with headers ->", status, "expected 201")
    print("body:", body.strip()[:400])
    return 0 if status in (200, 201) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))