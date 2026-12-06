"""FastAPI application exposing the contact endpoints for this slice.

Errors follow the platform convention: a stable machine code plus a short
message, both under the "error" key, with 422 for validation failures and
409 for the locked-primary conflict.
"""
from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from crm.db import build_engine, build_session_factory, init_schema
from crm.deps import get_db, get_scope
from crm.errors import DomainError
from crm.models import Company
from crm.schemas import (
    CompanyCreate,
    CompanyRead,
    ContactCreate,
    ContactRead,
    ContactUpdate,
    ContactWriteResponse,
)
from crm.services.contact import ContactService


def create_app(engine: Engine | None = None) -> FastAPI:
    """Build the application.

    ``engine`` lets tests inject an SQLite in-memory engine (StaticPool) so
    the suite never touches a real database; in production the lifespan hook
    builds the engine from CRM_DATABASE_URL.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        owned = engine if engine is not None else build_engine()
        if engine is None:
            init_schema(owned)
        app.state.engine = owned
        app.state.session_factory = build_session_factory(owned)
        yield
        if engine is None:
            owned.dispose()

    app = FastAPI(
        title="Member-space CRM - contact normalization slice",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.exception_handler(DomainError)
    async def _domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_body())

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/api/v1/crm/companies", response_model=CompanyRead, status_code=201, tags=["crm"])
    def create_company(
        payload: CompanyCreate,
        db: Session = Depends(get_db),
        scope: dict = Depends(get_scope),
    ) -> CompanyRead:
        company = Company(
            org_id=scope["org_id"],
            site_id=scope["site_id"],
            name=payload.name.strip(),
            created_by=scope["actor"],
        )
        db.add(company)
        db.flush()
        return CompanyRead.model_validate(company)

    @app.post(
        "/api/v1/crm/contacts",
        response_model=ContactWriteResponse,
        status_code=201,
        tags=["crm"],
    )
    def create_contact(
        payload: ContactCreate,
        db: Session = Depends(get_db),
        scope: dict = Depends(get_scope),
    ) -> ContactWriteResponse:
        service = ContactService(db, scope["org_id"], scope["site_id"], scope["actor"])
        contact, demoted_id = service.create(payload.model_dump(exclude_unset=True))
        return ContactWriteResponse(
            contact=ContactRead.model_validate(contact),
            demoted_contact_id=demoted_id,
        )

    @app.patch(
        "/api/v1/crm/contacts/{contact_id}",
        response_model=ContactWriteResponse,
        tags=["crm"],
    )
    def update_contact(
        contact_id: uuid.UUID,
        payload: ContactUpdate,
        db: Session = Depends(get_db),
        scope: dict = Depends(get_scope),
    ) -> ContactWriteResponse:
        service = ContactService(db, scope["org_id"], scope["site_id"], scope["actor"])
        contact, demoted_id = service.update(contact_id, payload.supplied_fields())
        return ContactWriteResponse(
            contact=ContactRead.model_validate(contact),
            demoted_contact_id=demoted_id,
        )

    @app.get(
        "/api/v1/crm/contacts/{contact_id}",
        response_model=ContactRead,
        tags=["crm"],
    )
    def read_contact(
        contact_id: uuid.UUID,
        db: Session = Depends(get_db),
        scope: dict = Depends(get_scope),
    ) -> ContactRead:
        service = ContactService(db, scope["org_id"], scope["site_id"], scope["actor"])
        return ContactRead.model_validate(service.get(contact_id))

    @app.get("/api/v1/crm/contacts", response_model=list[ContactRead], tags=["crm"])
    def list_contacts(
        db: Session = Depends(get_db),
        scope: dict = Depends(get_scope),
    ) -> list[ContactRead]:
        service = ContactService(db, scope["org_id"], scope["site_id"], scope["actor"])
        return [ContactRead.model_validate(row) for row in service.list()]

    return app


app = create_app()
