"""Domain errors shared by validation, services and the HTTP layer."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class DomainError(Exception):
    """A rule violation that maps to a stable error code and HTTP status."""

    code: str
    message: str
    field: str | None = None
    status_code: int = 422

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.code}: {self.message}"

    def to_body(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "field": self.field,
            }
        }


class ContactValidationError(DomainError):
    """Field-level normalization failure (HTTP 422)."""


class ConflictError(DomainError):
    """State conflict such as a locked primary contact (HTTP 409)."""

    status_code: int = 409


class NotFoundError(DomainError):
    """Missing entity (HTTP 404)."""

    status_code: int = 404


# Stable error codes for this ticket.
MOBILE_INVALID = "CRM_MOBILE_INVALID"
EMAIL_INVALID = "CRM_EMAIL_INVALID"
NAME_INVALID = "CRM_NAME_INVALID"
NO_CHANNEL = "CRM_CONTACT_NO_CHANNEL"
COMPANY_REQUIRED = "CRM_COMPANY_REQUIRED"
PRIMARY_LOCKED = "CRM_PRIMARY_CONTACT_LOCKED"
CONTACT_NOT_FOUND = "CRM_CONTACT_NOT_FOUND"
SCOPE_REQUIRED = "CRM_SCOPE_REQUIRED"
SCOPE_INVALID = "CRM_SCOPE_INVALID"
INVALID_IDENTITY = "CRM_MEMBER_IDENTITY_INVALID"
