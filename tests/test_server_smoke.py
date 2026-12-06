"""Start the real ASGI app once and check the documented health route.

The application object is the same one uvicorn serves, so this proves the
app builds its own engine (SQLite in-memory here) without external services.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from crm.app import app


def test_health_endpoint_responds_ok():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
