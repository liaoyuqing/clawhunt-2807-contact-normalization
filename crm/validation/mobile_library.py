"""Offline adapter over the optional `phonenumbers` library.

The ticketing rules allow an offline number library and forbid any online
validation service. This module is the only place that talks to such a
library: every call is a local, in-process parse -- there is no network, no
HTTP client and no telemetry. When the library is not installed the adapter
reports "not available" and the caller keeps its own deterministic rules, so
a missing optional dependency never changes the contract: an E.164 string or
a 422 CRM_MOBILE_INVALID.
"""
from __future__ import annotations

import re

try:  # optional dependency; any import failure simply means "not installed"
    import phonenumbers as _phonenumbers
except Exception:  # noqa: BLE001 - ImportError and friends all mean absent
    _phonenumbers = None

PHONENUMBERS_AVAILABLE = _phonenumbers is not None

# A well-formed E.164 result: a plus sign followed by 8-15 digits.
_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def library_mobile(digits: str) -> str | None:
    """Return E.164 for a mainland body, or None when unusable.

    `digits` is the 11-digit national significant number the caller has
    already accepted. Only a well-formed E.164 answer is handed back: a
    missing library, a parse error or a rejected number all return None so
    the caller falls back to its built-in rules.
    """
    if _phonenumbers is None or not digits:
        return None
    try:
        parsed = _phonenumbers.parse(digits, "CN")
        if not _phonenumbers.is_valid_number(parsed):
            return None
        formatted = _phonenumbers.format_number(
            parsed, _phonenumbers.PhoneNumberFormat.E164
        )
    except Exception:  # noqa: BLE001 - a broken library must not break us
        return None
    if not isinstance(formatted, str) or not _E164.match(formatted):
        return None
    return formatted
