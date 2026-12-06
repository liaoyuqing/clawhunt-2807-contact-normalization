"""FastAPI dependencies (engine, session, tenant scope)."""
from __future__ import annotations

import os
import uuid
from typing import Iterator

from fastapi import Depends, Header, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_ORG_ID = uuid.UUID("00000000-0000-7000-8000-000000000001")
DEFAULT_SITE_ID = uuid.UUID("00000000-0000-7000-8000-000000000002")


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
    """Resolve the tenant scope from headers.

    A real deployment takes org/site/actor from the verified token; this
    slice reads them from headers so the demo stays runnable without an
    identity provider (documented in README as the integration point).
    """
    org = uuid.UUID(x_org_id) if x_org_id else DEFAULT_ORG_ID
    site = uuid.UUID(x_site_id) if x_site_id else DEFAULT_SITE_ID
    actor = x_actor or os.environ.get("CRM_DEFAULT_ACTOR", "demo-user")
    return {"org_id": org, "site_id": site, "actor": actor}
