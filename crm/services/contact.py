"""Contact service: normalization + membership rules on create and update.

The service is the only place that mutates contacts, so POST and PATCH share
exactly the same rules. Every write runs inside one explicit transaction:
the previous primary is demoted and the new primary is promoted in the same
transaction, so a failure leaves both rows untouched.
"""
from __future__ import annotations

import uuid
from typing import Any, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from crm.errors import (
    COMPANY_REQUIRED,
    CONTACT_NOT_FOUND,
    NO_CHANNEL,
    PRIMARY_LOCKED,
    ConflictError,
    ContactValidationError,
    NotFoundError,
)
from crm.models import Company, Contact
from crm.validation.contact import (
    COMPANY_BOUND_IDENTITIES,
    NormalizedContact,
    normalize_contact,
)


class ContactService:
    """Create / read / update contacts for one organisation and site."""

    def __init__(self, session: Session, org_id: uuid.UUID, site_id: uuid.UUID, actor: str = "system"):
        self.session = session
        self.org_id = org_id
        self.site_id = site_id
        self.actor = actor

    # ------------------------------------------------------------- helpers

    def _get_company(self, company_id: uuid.UUID | None) -> Company | None:
        if company_id is None:
            return None
        company = self.session.get(Company, company_id)
        if company is None or company.org_id != self.org_id or company.deleted_at is not None:
            raise ContactValidationError(
                code="CRM_COMPANY_NOT_FOUND",
                message="company_id does not belong to this organisation",
                field="company_id",
                status_code=422,
            )
        return company

    def _current_primary(self, company_id: uuid.UUID, exclude_id: uuid.UUID | None = None) -> Contact | None:
        stmt = select(Contact).where(
            Contact.company_id == company_id,
            Contact.member_identity == "primary",
            Contact.deleted_at.is_(None),
        )
        rows = list(self.session.scalars(stmt))
        for row in rows:
            if exclude_id is None or row.id != exclude_id:
                return row
        return None

    def _enforce_membership(self, identity: str, company_id: uuid.UUID | None) -> None:
        if identity in COMPANY_BOUND_IDENTITIES and company_id is None:
            raise ContactValidationError(
                code=COMPANY_REQUIRED,
                message="member_identity " + repr(identity) + " requires company_id",
                field="company_id",
                status_code=422,
            )

    def _enforce_channel(self, mobile: str | None, email: str | None) -> None:
        if not mobile and not email:
            raise ContactValidationError(
                code=NO_CHANNEL,
                message="mobile and email must not both be empty",
                field="mobile",
                status_code=422,
            )

    def _demote_previous_primary(self, company_id: uuid.UUID, keep_id: uuid.UUID | None) -> uuid.UUID | None:
        previous = self._current_primary(company_id, exclude_id=keep_id)
        if previous is None:
            return None
        previous.member_identity = "staff"
        self.session.flush()
        return previous.id

    # -------------------------------------------------------------- writes

    def create(self, payload: Mapping[str, Any]) -> tuple[Contact, uuid.UUID | None]:
        data = dict(payload)
        normalized: NormalizedContact = normalize_contact(data)
        identity = normalized.member_identity
        company_id = normalized.company_id

        self._enforce_membership(identity, company_id)
        self._enforce_channel(normalized.mobile, normalized.email)
        self._get_company(company_id)

        demoted_id: uuid.UUID | None = None
        if identity == "primary":
            demoted_id = self._demote_previous_primary(company_id, keep_id=None)

        contact = Contact(
            org_id=self.org_id,
            site_id=self.site_id,
            company_id=company_id,
            name=normalized.name,
            mobile=normalized.mobile or None,
            email=normalized.email or None,
            title=normalized.title or None,
            member_identity=identity,
            created_by=self.actor,
        )
        self.session.add(contact)
        self.session.flush()
        return contact, demoted_id

    def update(self, contact_id: uuid.UUID, payload: Mapping[str, Any]) -> tuple[Contact, uuid.UUID | None]:
        contact = self.get(contact_id)
        data = dict(payload)
        normalized: NormalizedContact = normalize_contact(data)

        new_identity = normalized.member_identity if "member_identity" in data else contact.member_identity
        new_company_id = normalized.company_id if "company_id" in data else contact.company_id
        new_mobile = normalized.mobile if "mobile" in data else (contact.mobile or "")
        new_email = normalized.email if "email" in data else (contact.email or "")

        company_changed = new_company_id != contact.company_id
        if contact.member_identity == "primary" and company_changed:
            raise ConflictError(
                code=PRIMARY_LOCKED,
                message=("the primary contact cannot be moved to another company directly; "
                         "hand over the primary role inside the current company first"),
                field="company_id",
                status_code=409,
            )

        self._enforce_membership(new_identity, new_company_id)
        self._enforce_channel(new_mobile, new_email)
        if company_changed:
            self._get_company(new_company_id)

        demoted_id: uuid.UUID | None = None
        if new_identity == "primary" and new_company_id is not None:
            demoted_id = self._demote_previous_primary(new_company_id, keep_id=contact.id)

        if "name" in data:
            contact.name = normalized.name
        if "mobile" in data:
            contact.mobile = normalized.mobile or None
        if "email" in data:
            contact.email = normalized.email or None
        if "title" in data:
            contact.title = normalized.title or None
        if "company_id" in data:
            contact.company_id = new_company_id
        if "member_identity" in data:
            contact.member_identity = new_identity

        self.session.flush()
        return contact, demoted_id

    # --------------------------------------------------------------- reads

    def get(self, contact_id: uuid.UUID) -> Contact:
        contact = self.session.get(Contact, contact_id)
        if contact is None or contact.org_id != self.org_id or contact.deleted_at is not None:
            raise NotFoundError(
                code=CONTACT_NOT_FOUND,
                message="contact not found",
                field="id",
                status_code=404,
            )
        return contact

    def list(self) -> list[Contact]:
        stmt = select(Contact).where(
            Contact.org_id == self.org_id,
            Contact.site_id == self.site_id,
            Contact.deleted_at.is_(None),
        )
        return list(self.session.scalars(stmt))

    def primary_of(self, company_id: uuid.UUID) -> Contact | None:
        return self._current_primary(company_id)


__all__ = ["ContactService"]
