"""Prove the safety rules against the live ASGI app, not just the unit layer."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from crm.app import create_app  # noqa: E402
from crm.db import build_engine, init_schema  # noqa: E402

ORG = "00000000-0000-7000-8000-000000000001"
SITE = "00000000-0000-7000-8000-000000000002"
HEADERS = {"X-Org-Id": ORG, "X-Site-Id": SITE, "X-Actor": "safety-check"}
CRLF = re.compile(r"[\r\n\x00]")


def main() -> int:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    init_schema(engine)
    app = create_app(engine=engine)
    failures = []
    with TestClient(app) as client:
        hostile = "1" + "a" * 5000
        response = client.post(
            "/api/v1/crm/contacts",
            json={"name": "hostile payload", "mobile": hostile},
            headers=HEADERS,
        )
        body = response.json()["error"]
        message = body["message"]
        print("status:", response.status_code)
        print("code:", body["code"])
        print("message length:", len(message))
        print("message:", message)
        print("raw body bytes:", len(response.content))
        checks = {
            "status_is_422": response.status_code == 422,
            "message_under_200": len(message) < 200,
            "hostile_not_echoed": hostile not in response.text,
            "body_under_1kb": len(response.content) < 1024,
            "no_control_chars": CRLF.search(message) is None,
        }
        for name, ok in checks.items():
            print(f"check {name}: {'OK' if ok else 'FAIL'}")
            if not ok:
                failures.append(name)

        control = "1380000\n0001\x00tail"
        escaped = client.post(
            "/api/v1/crm/contacts",
            json={"name": "control payload", "mobile": control},
            headers=HEADERS,
        )
        escaped_error = escaped.json()["error"]
        print("control status:", escaped.status_code)
        print("control message:", escaped_error["message"])
        control_ok = CRLF.search(escaped_error["message"]) is None
        print(f"check control_escaped: {'OK' if control_ok else 'FAIL'}")
        if not control_ok:
            failures.append("control_escaped")

    print("FAILURES:", json.dumps(failures))
    print("RESULT:", "OK" if not failures else "FAILED")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())