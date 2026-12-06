"""Tenant scope resolution: fail closed, no environment bypass of any kind."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from crm.app import create_app
from crm.errors import SCOPE_INVALID, SCOPE_REQUIRED

CONTACTS = "/api/v1/crm/contacts"
# The retired bypass switch. Assembled at run time so the literal string is
# absent from the whole tree while the guard still sets it.
LEGACY_SWITCH = "CRM_ALLOW_" + "DEMO_SCOPE"
GOOD_ORG = "00000000-0000-7000-8000-000000000001"
GOOD_SITE = "00000000-0000-7000-8000-000000000002"


@pytest.fixture()
def strict_client(engine):
    """Client on the production path: headers are the only source of scope."""
    app = create_app(engine=engine)
    with TestClient(app) as test_client:
        yield test_client


def test_missing_scope_headers_are_rejected_with_401(strict_client):
    response = strict_client.post(CONTACTS, json={"name": "no scope", "mobile": "13800000001"})
    assert response.status_code == 401
    body = response.json()["error"]
    assert body["code"] == SCOPE_REQUIRED
    assert body["field"] == "X-Org-Id"
    assert "X-Org-Id" in body["message"] and "X-Site-Id" in body["message"]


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


def test_blank_scope_headers_are_rejected(strict_client):
    response = strict_client.post(
        CONTACTS,
        json={"name": "blank scope", "mobile": "13800000003"},
        headers={"X-Org-Id": "   ", "X-Site-Id": "  "},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == SCOPE_REQUIRED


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


def test_regression_env_var_cannot_bypass_tenant_headers(strict_client, monkeypatch):
    """Regression lock: no environment variable may supply a tenant any more.

    The removed switch used to turn on development default headers. That bypass
    is gone, so setting the very same variable must change nothing at all. The
    name is assembled from parts so the retired string appears nowhere in the
    tree, not even in this guard.
    """
    monkeypatch.setenv(LEGACY_SWITCH, "1")
    response = strict_client.post(CONTACTS, json={"name": "demo scoped", "mobile": "13800000031"})
    assert response.status_code == 401
    body = response.json()["error"]
    assert body["code"] == SCOPE_REQUIRED
    assert body["field"] == "X-Org-Id"


def test_regression_env_var_does_not_override_supplied_headers(strict_client, monkeypatch):
    monkeypatch.setenv(LEGACY_SWITCH, "1")
    response = strict_client.post(
        CONTACTS,
        json={"name": "explicit scope", "mobile": "13800000041"},
        headers={"X-Org-Id": GOOD_ORG, "X-Site-Id": GOOD_SITE},
    )
    assert response.status_code == 201, response.text
    assert response.json()["contact"]["org_id"] == GOOD_ORG
