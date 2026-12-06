"""Pydantic schemas for the contact endpoints.

These schemas only describe shape and types. Every business rule (and its
stable CRM_* error code) lives in crm.validation.contact and
crm.services.contact so that POST and PATCH behave identically.
"""
from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ContactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="Display name, 1-50 characters after normalization")
    mobile: str | None = Field(default=None, description="Mobile, any of the accepted formats")
    email: str | None = Field(default=None, description="E-mail address")
    title: str | None = Field(default=None, description="Job title")
    member_identity: str | None = Field(
        default="customer", description="primary | staff | customer"
    )
    company_id: uuid.UUID | None = Field(default=None, description="Owning member company")


class ContactUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    mobile: str | None = None
    email: str | None = None
    title: str | None = None
    member_identity: str | None = None
    company_id: uuid.UUID | None = None

    def supplied_fields(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class ContactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    company_id: uuid.UUID | None
    name: str
    mobile: str | None
    email: str | None
    title: str | None
    member_identity: str


class ContactWriteResponse(BaseModel):
    contact: ContactRead
    demoted_contact_id: uuid.UUID | None = None


class CompanyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)


class CompanyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    name: str
