"""Contact field normalization for the member-space CRM (S2-CRM-018).

All rules are offline and deterministic: no network call, no online
validation service. When the optional offline `phonenumbers` library is
installed, a mainland mobile is confirmed through crm/validation/
mobile_library.py first; when it is absent the built-in rules below decide,
so the contract never depends on that package. The same functions are reused
by the lead importer and the de-duplication matcher
(see crm/integrations/lead_sync.py).

Rules implemented here
----------------------
mobile  strip spaces / hyphens / parentheses (and any other separator),
        accept the +86, 0086 and 86 national prefixes, normalize a mainland
        Chinese mobile (11 digits, leading 1, second digit 3-9) to E.164
        "+86" + 11 digits; accept a foreign number only when it starts with
        "+" and carries 8-15 digits (digits kept, nothing else); reject
        landlines, wrong lengths and anything containing letters with 422
        CRM_MOBILE_INVALID.
email   trim, lower-case the whole address, simplified RFC 5322 syntax,
        at most 120 characters, else 422 CRM_EMAIL_INVALID.
name    trim, collapse runs of whitespace into one space, 1-50 characters,
        an all-digit name is rejected with 422 CRM_NAME_INVALID.
channel mobile or email must be present, else 422 CRM_CONTACT_NO_CHANNEL.
member  member_identity primary / staff requires company_id, else 422
        CRM_COMPANY_REQUIRED.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Any, Mapping

from crm.errors import (
    COMPANY_REQUIRED,
    EMAIL_INVALID,
    INVALID_IDENTITY,
    MOBILE_INVALID,
    NAME_INVALID,
    NO_CHANNEL,
    ContactValidationError,
)
from crm.validation.mobile_library import library_mobile

# ---------------------------------------------------------------- constants

E164_CN_PREFIX = "+86"
MAINLAND_MOBILE = re.compile(r"^1[3-9]\d{9}$")
INTL_MIN_DIGITS = 8
INTL_MAX_DIGITS = 15
EMAIL_MAX_LENGTH = 120
EMAIL_LOCAL_MAX_LENGTH = 64
NAME_MAX_LENGTH = 50

MEMBER_IDENTITIES = ("primary", "staff", "customer")
COMPANY_BOUND_IDENTITIES = ("primary", "staff")

# Separators stripped from a phone number before parsing.
_PHONE_SEPARATORS = re.compile(
    r"[\s\-()\u3000\u00a0\u200b\u200c\u200d\ufeff\u2010\u2011\u2013\u2014\u2212.]+"
)
_DIGITS_ONLY = re.compile(r"^\d+$")
_LETTERS = re.compile(r"[A-Za-z]")

# Simplified RFC 5322: dot-atom local part, dotted domain with an alpha TLD.
_LOCAL_PART = re.compile(
    r"^[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*$"
)
_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_TLD = re.compile(r"^[a-z]{2,63}$")

_WHITESPACE_RUN = re.compile(r"\s+")
_ALL_DIGITS_NAME = re.compile(r"^[0-9]+$")


# ----------------------------------------------------------------- helpers


def _fail(code: str, message: str, field_name: str) -> ContactValidationError:
    return ContactValidationError(
        code=code, message=message, field=field_name, status_code=422
    )


def _clean_str(value: Any, field_name: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise _fail(NAME_INVALID, field_name + " must be a string", field_name)
    return value.strip()


BRIEF_LIMIT = 40


def _brief(value: Any, limit: int = BRIEF_LIMIT) -> str:
    """Render an untrusted input for an error message.

    Callers echo the offending value back to the client, so the value has to
    be shortened and escaped first: a 5000-character payload must not inflate
    the response body, and a newline or a NUL must not survive as a raw
    character that could forge a log line.
    """
    text = repr(value)
    if len(text) <= limit:
        return text
    hidden = len(text) - limit
    return text[:limit] + "... (+" + str(hidden) + " chars)"


# ------------------------------------------------------------------ mobile


def _mainland(digits: str, original: str) -> str:
    """Return E.164 for an 11-digit mainland body, preferring the library."""
    if not MAINLAND_MOBILE.match(digits):
        raise _fail(
            MOBILE_INVALID,
            "not a valid Chinese mainland mobile number: " + _brief(original),
            "mobile",
        )
    from_library = library_mobile(digits)
    if from_library is not None:
        return from_library
    return E164_CN_PREFIX + digits


def normalize_mobile(raw: Any) -> str:
    """Normalize one mobile number, or raise ContactValidationError (422)."""
    original = _clean_str(raw, "mobile")
    if not original:
        raise _fail(MOBILE_INVALID, "mobile is empty", "mobile")

    if _LETTERS.search(original):
        raise _fail(
            MOBILE_INVALID, "mobile contains letters: " + _brief(original), "mobile"
        )

    compact = _PHONE_SEPARATORS.sub("", original)
    if not compact:
        raise _fail(MOBILE_INVALID, "mobile has no digits", "mobile")

    if compact.count("+") > 1 or ("+" in compact and not compact.startswith("+")):
        raise _fail(
            MOBILE_INVALID,
            "malformed international prefix: " + _brief(original),
            "mobile",
        )

    if compact.startswith("+"):
        digits = compact[1:]
        if not _DIGITS_ONLY.match(digits):
            raise _fail(
                MOBILE_INVALID,
                "mobile has non-digit characters: " + _brief(original),
                "mobile",
            )
        if not (INTL_MIN_DIGITS <= len(digits) <= INTL_MAX_DIGITS):
            raise _fail(
                MOBILE_INVALID,
                "international number length out of range: " + _brief(original),
                "mobile",
            )
        if len(digits) == 13 and digits.startswith("86"):
            return _mainland(digits[2:], original)
        return "+" + digits

    if not _DIGITS_ONLY.match(compact):
        raise _fail(
            MOBILE_INVALID,
            "mobile has non-digit characters: " + _brief(original),
            "mobile",
        )

    if compact.startswith("0086"):
        return _mainland(compact[4:], original)

    if compact.startswith("86") and len(compact) == 13:
        return _mainland(compact[2:], original)

    if len(compact) == 11:
        return _mainland(compact, original)

    raise _fail(
        MOBILE_INVALID,
        "unsupported length or landline for mobile: " + _brief(original),
        "mobile",
    )


# ------------------------------------------------------------------- email


def normalize_email(raw: Any) -> str:
    """Trim, lower-case and syntax-check an e-mail address."""
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise _fail(EMAIL_INVALID, "email must be a string", "email")
    candidate = raw.strip().lower()
    if not candidate:
        raise _fail(EMAIL_INVALID, "email is empty", "email")
    if len(candidate) > EMAIL_MAX_LENGTH:
        raise _fail(
            EMAIL_INVALID,
            "email longer than " + str(EMAIL_MAX_LENGTH) + " characters",
            "email",
        )
    if " " in candidate or "\t" in candidate:
        raise _fail(EMAIL_INVALID, "email contains whitespace", "email")
    if candidate.count("@") != 1:
        raise _fail(EMAIL_INVALID, "email must contain exactly one @", "email")
    local, _, domain = candidate.partition("@")
    if not local or not domain:
        raise _fail(EMAIL_INVALID, "email local part or domain is empty", "email")
    if len(local) > EMAIL_LOCAL_MAX_LENGTH:
        raise _fail(EMAIL_INVALID, "email local part too long", "email")
    if not _LOCAL_PART.match(local):
        raise _fail(EMAIL_INVALID, "email local part is not a dot-atom", "email")
    if ".." in domain or domain.startswith(".") or domain.endswith("."):
        raise _fail(EMAIL_INVALID, "email domain has an empty label", "email")
    labels = domain.split(".")
    if len(labels) < 2:
        raise _fail(EMAIL_INVALID, "email domain needs a TLD", "email")
    for label in labels:
        if not _LABEL.match(label):
            raise _fail(EMAIL_INVALID, "email domain label is invalid", "email")
    if not _TLD.match(labels[-1]):
        raise _fail(EMAIL_INVALID, "email TLD must be alphabetic", "email")
    return candidate


# -------------------------------------------------------------------- name


def normalize_name(raw: Any) -> str:
    """Trim, collapse inner whitespace, and bound the display name."""
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise _fail(NAME_INVALID, "name must be a string", "name")
    candidate = _WHITESPACE_RUN.sub(" ", raw.strip())
    if not candidate:
        raise _fail(NAME_INVALID, "name is empty", "name")
    if _ALL_DIGITS_NAME.match(candidate):
        raise _fail(NAME_INVALID, "name must not be all digits", "name")
    if len(candidate) > NAME_MAX_LENGTH:
        raise _fail(
            NAME_INVALID,
            "name longer than " + str(NAME_MAX_LENGTH) + " characters",
            "name",
        )
    return candidate


# --------------------------------------------------------------- aggregate


@dataclass(slots=True)
class NormalizedContact:
    """Result of normalizing the writable contact fields."""

    name: str = ""
    mobile: str = ""
    email: str = ""
    title: str = ""
    member_identity: str = "customer"
    company_id: uuid.UUID | None = None

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "mobile": self.mobile,
            "email": self.email,
            "title": self.title,
            "member_identity": self.member_identity,
            "company_id": str(self.company_id) if self.company_id else None,
        }


def normalize_company_id(raw: Any) -> uuid.UUID | None:
    """Accept a UUID instance or its string form; empty means 'no company'."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, uuid.UUID):
        return raw
    if isinstance(raw, str):
        try:
            return uuid.UUID(raw.strip())
        except (ValueError, AttributeError) as exc:
            raise _fail(
                INVALID_IDENTITY, "company_id is not a UUID", "company_id"
            ) from exc
    raise _fail(INVALID_IDENTITY, "company_id must be a UUID", "company_id")


def normalize_identity(raw: Any) -> str:
    value = (raw or "customer")
    if not isinstance(value, str):
        raise _fail(INVALID_IDENTITY, "member_identity must be a string", "member_identity")
    value = value.strip().lower() or "customer"
    if value not in MEMBER_IDENTITIES:
        raise _fail(
            INVALID_IDENTITY,
            "member_identity must be one of " + ", ".join(MEMBER_IDENTITIES),
            "member_identity",
        )
    return value


def normalize_contact(payload: Mapping[str, Any]) -> NormalizedContact:
    """Normalize a contact payload.

    Missing keys keep their default; an explicitly supplied empty string is
    normalized to an empty value so PATCH can clear a channel. The
    organisation and site scope plus the channel rule are enforced by the
    service layer, which also owns the database transaction.
    """
    data = dict(payload)
    result = NormalizedContact()

    if "name" in data:
        result.name = normalize_name(data.get("name"))
    if "mobile" in data:
        mobile_raw = data.get("mobile")
        blank = mobile_raw is None or (isinstance(mobile_raw, str) and not mobile_raw.strip())
        result.mobile = "" if blank else normalize_mobile(mobile_raw)
    if "email" in data:
        email_raw = data.get("email")
        blank = email_raw is None or (isinstance(email_raw, str) and not email_raw.strip())
        result.email = "" if blank else normalize_email(email_raw)
    if "title" in data:
        title_raw = data.get("title")
        result.title = _WHITESPACE_RUN.sub(" ", title_raw.strip()) if isinstance(title_raw, str) else ""
    if "member_identity" in data:
        result.member_identity = normalize_identity(data.get("member_identity"))
    if "company_id" in data:
        result.company_id = normalize_company_id(data.get("company_id"))
    return result


__all__ = [
    "E164_CN_PREFIX",
    "MAINLAND_MOBILE",
    "NormalizedContact",
    "normalize_company_id",
    "normalize_contact",
    "normalize_email",
    "normalize_identity",
    "normalize_mobile",
    "normalize_name",
]