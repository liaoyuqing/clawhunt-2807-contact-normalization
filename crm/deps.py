"""FastAPI dependencies (engine, session, tenant scope).

Tenant isolation is fail-closed: a request without the gateway headers is
rejected with 401 CRM_SCOPE_REQUIRED. The demo defaults are reachable only
when CRM_ALLOW_DEMO_SCOPE is explicitly set to 1, so a misconfigured
deployment cannot silently fall back to a shared tenant.
"""
from __future__ import annotations

import os
import uuid
from typing import Iterator

from fastapi import Depends, Header, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from crm.errors import SCOPE_INVALID, SCOPE_REQUIRED, DomainError

DEFAULT_ORG_ID = uuid.UUID("00000000-0000-7000-8000-000000000001")
DEFAULT_SITE_ID = uuid.UUID("00000000-0000-7000-8000-000000000002")
DEMO_SCOPE_ENV = "CRM_ALLOW_DEMO_SCOPE"


def demo_scope_allowed() -> bool:
    """True only when the operator explicitly opts into demo defaults."""
    return os.environ.get(DEMO_SCOPE_ENV, "").strip().lower() in ("1", "true", "yes", "on")


def _parse_uuid(value: str, header_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(value.strip())
    except (ValueError, AttributeError) as exc:
        raise DomainError(
            code=SCOPE_INVALID,
            message=header_name + " must be a UUID",
            field=header_name,
            status_code=401,
        ) from exc


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_session_factory(request: Request) -> sessionmaker[Session]:
    return request.app.state.session_factory


def get_db(factory: sessionmaker[Session] = Depends(get_session_factory)) -> Iterator[Session]:
    """One transaction per request: commit on success, rollback on error."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_scope(
    x_org_id: str | None = Header(default=None, alias="X-Org-Id"),
    x_site_id: str | None = Header(default=None, alias="X-Site-Id"),
    x_actor: str | None = Header(default=None, alias="X-Actor"),
) -> dict:
    """Resolve the tenant scope from the gateway headers (fail closed).

    In production the gateway authenticates the caller and injects
    X-Org-Id / X-Site-Id / X-Actor after verifying the token. This resolver
    never invents a tenant: missing headers raise 401 CRM_SCOPE_REQUIRED.
    Setting CRM_ALLOW_DEMO_SCOPE=1 enables the development defaults for the
    demo server and the test fixtures only.
    """
    has_org = bool(x_org_id and x_org_id.strip())
    has_site = bool(x_site_id and x_site_id.strip())

    if not (has_org and has_site):
        if not demo_scope_allowed():
            missing = []
            if not has_org:
                missing.append("X-Org-Id")
            if not has_site:
                missing.append("X-Site-Id")
            raise DomainError(
                code=SCOPE_REQUIRED,
                message="missing tenant scope header(s): " + ", ".join(missing),
                field=missing[0],
                status_code=401,
            )
        return {
            "org_id": DEFAULT_ORG_ID,
            "site_id": DEFAULT_SITE_ID,
            "actor": x_actor or os.environ.get("CRM_DEFAULT_ACTOR", "demo-actor"),
        }

    return {
        "org_id": _parse_uuid(x_org_id, "X-Org-Id"),
        "site_id": _parse_uuid(x_site_id, "X-Site-Id"),
        "actor": x_actor or "gateway-actor",
    }
