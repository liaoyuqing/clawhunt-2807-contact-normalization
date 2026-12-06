"""Demo reuse point: the lead importer reuses the same normalizer.

Ticket requirement: "normalization functions live in
crm/validation/contact.py so leads and de-duplication can reuse them". This
module is that consumer. It shows the two reuse patterns:

1. normalize a raw lead payload before it becomes a contact;
2. build the de-duplication key from the normalized values so that
   "+86 138-0000-0001" and "13800000001" hash to the same bucket.

No network access; all work is pure in-process computation.
"""
from __future__ import annotations

import hashlib
from typing import Any, Mapping

from crm.validation.contact import (
    normalize_contact,
    normalize_email,
    normalize_mobile,
)


def dedupe_key(mobile: str | None = None, email: str | None = None) -> str:
    """Stable de-duplication key built from normalized channel values.

    Mobile wins over e-mail because a phone number identifies a person more
    reliably in this domain; both are normalized first, so two spellings of
    the same number produce the same key.
    """
    parts: list[str] = []
    if mobile:
        parts.append("m:" + normalize_mobile(mobile))
    if email:
        parts.append("e:" + normalize_email(email))
    if not parts:
        raise ValueError("dedupe_key needs at least one channel")
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return digest[:32]


def prepare_lead(payload: Mapping[str, Any]) -> dict:
    """Normalize a raw lead payload into contact-shaped fields.

    Raises ContactValidationError with the same CRM_* codes the write
    endpoints use, so the importer surfaces identical errors to operators.
    """
    normalized = normalize_contact(payload)
    prepared = {
        "name": normalized.name,
        "mobile": normalized.mobile or None,
        "email": normalized.email or None,
        "title": normalized.title or None,
        "member_identity": normalized.member_identity,
        "company_id": normalized.company_id,
    }
    prepared["dedupe_key"] = dedupe_key(prepared["mobile"], prepared["email"])
    return prepared


__all__ = ["dedupe_key", "prepare_lead"]
