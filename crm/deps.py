"""FastAPI dependencies (engine, session, tenant scope).

Tenant isolation is fail-closed: a request without the gateway headers is
rejected with 401 CRM_SCOPE_REQUIRED. No environment variable, flag or
default value can supply a tenant: the only source of org_id / site_id is
the request itself, so a misconfigured or half-deployed gateway can never
silently read or write a shared tenant.
"""
from __future__ import annotations

import uuid
from typing import Iterator

from fastapi import Depends, Header, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from crm.errors import SCOPE_INVALID, SCOPE_REQUIRED, DomainError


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
    never invents a tenant and consults no environment variable: a missing
    or blank header raises 401 CRM_SCOPE_REQUIRED, a header that is not a
    UUID raises 401 CRM_SCOPE_INVALID. There is no demo or development
    bypass of any kind.
    """
    missing = []
    if not (x_org_id and x_org_id.strip()):
        missing.append("X-Org-Id")
    if not (x_site_id and x_site_id.strip()):
        missing.append("X-Site-Id")
    if missing:
        raise DomainError(
            code=SCOPE_REQUIRED,
            message="missing tenant scope header(s): " + ", ".join(missing),
            field=missing[0],
            status_code=401,
        )

    return {
        "org_id": _parse_uuid(x_org_id, "X-Org-Id"),
        "site_id": _parse_uuid(x_site_id, "X-Site-Id"),
        "actor": x_actor or "gateway-actor",
    }
