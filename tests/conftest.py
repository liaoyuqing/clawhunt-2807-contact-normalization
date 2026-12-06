"""Shared fixtures: one SQLite in-memory database per test, no network."""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from crm.app import create_app
from crm.db import build_engine, build_session_factory, init_schema
from crm.models import Company

ORG_ID = uuid.UUID("00000000-0000-7000-8000-000000000001")
SITE_ID = uuid.UUID("00000000-0000-7000-8000-000000000002")


@pytest.fixture()
def engine():
    eng = build_engine("sqlite+pysqlite:///:memory:")
    init_schema(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session_factory(engine):
    return build_session_factory(engine)


@pytest.fixture()
def client(engine):
    app = create_app(engine=engine)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def headers():
    return {
        "X-Org-Id": str(ORG_ID),
        "X-Site-Id": str(SITE_ID),
        "X-Actor": "pytest-actor",
    }


@pytest.fixture()
def company_id(client, headers) -> str:
    response = client.post(
        "/api/v1/crm/companies", json={"name": "Fixture Member Co"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture()
def other_company_id(client, headers) -> str:
    response = client.post(
        "/api/v1/crm/companies", json={"name": "Second Member Co"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]
