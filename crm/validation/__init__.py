"""Validation helpers. Normalization is pure and offline."""
from crm.validation.contact import (
    NormalizedContact,
    normalize_contact,
    normalize_email,
    normalize_mobile,
    normalize_name,
)

__all__ = [
    "NormalizedContact",
    "normalize_contact",
    "normalize_email",
    "normalize_mobile",
    "normalize_name",
]
