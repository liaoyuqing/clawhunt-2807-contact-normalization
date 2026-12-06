"""Tenant scope resolution: fail closed by default, demo switch is explicit."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from crm.app import create_app
from crm.errors import SCOPE_INVALID, SCOPE_REQUIRED

CONTACTS = "/api/v1/crm/contacts"
GOOD_ORG = "00000000-0000-7000-8000-000000000001"
GOOD_SITE = "00000000-0000-7000-8000-000000000002"


@pytest.fixture()
def strict_client(engine, monkeypatch):
    """Client with the demo switch off (the production default)."""
    monkeypatch.delenv("CRM_ALLOW_DEMO_SCOPE", raising=False)
    app = create_app(engine=engine)
    with TestClient(app) as test_client:
        yield test_client


def test_missing_scope_headers_are_rejected_with_401(strict_client):
    response = strict_client.post(CONTACTS, json={"name": "no scope", "mobile": "13800000001"})
    assert response.status_code == 401
    body = response.json()["error"]
    assert body["code"] == SCOPE_REQUIRED
    assert body["field"] == "X-Org-Id"


def test_partial_scope_headers_are_rejected(strict_client):
    response = strict_client.post(
        CONTACTS,
        json={"name": "half scope", "mobile": "13800000002"},
        headers={"X-Org-Id": GOOD_ORG},
    )
    assert response.status_code == 401
    body = response.json()["error"]
    assert body["code"] == SCOPE_REQUIRED
    assert body["field"] == "X-Site-Id"


def test_malformed_scope_header_is_rejected(strict_client):
    response = strict_client.post(
        CONTACTS,
        json={"name": "bad scope", "mobile": "13800000011"},
        headers={"X-Org-Id": "not-a-uuid", "X-Site-Id": GOOD_SITE},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == SCOPE_INVALID


def test_valid_scope_headers_are_accepted(strict_client):
    response = strict_client.post(
        CONTACTS,
        json={"name": "scoped contact", "mobile": "13800000021"},
        headers={"X-Org-Id": GOOD_ORG, "X-Site-Id": GOOD_SITE, "X-Actor": "gateway"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["contact"]["org_id"] == GOOD_ORG


def test_demo_switch_restores_the_default_scope(engine, monkeypatch):
    monkeypatch.setenv("CRM_ALLOW_DEMO_SCOPE", "1")
    app = create_app(engine=engine)
    with TestClient(app) as test_client:
        response = test_client.post(CONTACTS, json={"name": "demo scoped", "mobile": "13800000031"})
    assert response.status_code == 201, response.text


def test_demo_switch_does_not_override_supplied_headers(engine, monkeypatch):
    monkeypatch.setenv("CRM_ALLOW_DEMO_SCOPE", "1")
    app = create_app(engine=engine)
    with TestClient(app) as test_client:
        response = test_client.post(
            CONTACTS,
            json={"name": "explicit scope", "mobile": "13800000041"},
            headers={"X-Org-Id": GOOD_ORG, "X-Site-Id": GOOD_SITE},
        )
    assert response.status_code == 201
    assert response.json()["contact"]["org_id"] == GOOD_ORG
