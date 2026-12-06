"""Field rules for e-mail and name, the reuse seam, and transaction safety."""
from __future__ import annotations

import pytest

from crm.errors import (
    COMPANY_REQUIRED,
    EMAIL_INVALID,
    MOBILE_INVALID,
    NAME_INVALID,
    ContactValidationError,
)
from crm.integrations.lead_sync import dedupe_key, prepare_lead
from crm.validation.contact import (
    normalize_contact,
    normalize_email,
    normalize_mobile,
    normalize_name,
)

EMAIL_CASES = [
    ("trim-and-lower", "  Contact.A@Example.TEST  ", "contact.a@example.test"),
    ("already-lower", "ops@member-space.test", "ops@member-space.test"),
    ("plus-tag", "Sales+Leads@Example.TEST", "sales+leads@example.test"),
    ("subdomain", "A@Mail.Example.TEST", "a@mail.example.test"),
    ("underscore-local", "first_last@example.test", "first_last@example.test"),
    ("hyphen-domain", "x@my-company.example", "x@my-company.example"),
    ("no-at", "not-an-email", EMAIL_INVALID),
    ("two-at", "a@@b.example", EMAIL_INVALID),
    ("empty-domain", "user@", EMAIL_INVALID),
    ("empty-local", "@example.test", EMAIL_INVALID),
    ("space-inside", "user name@example.test", EMAIL_INVALID),
    ("no-tld", "user@example", EMAIL_INVALID),
    ("double-dot", "user@example..com", EMAIL_INVALID),
    ("bad-domain-label", "user@-example.test", EMAIL_INVALID),
    ("numeric-tld", "user@example.123", EMAIL_INVALID),
    ("too-long", "a" * 110 + "@example.test", EMAIL_INVALID),
]

NAME_CASES = [
    ("trim", "  contact-b  ", "contact-b"),
    ("collapse", "contact     b", "contact b"),
    ("single-char", "L", "L"),
    ("cjk", "\u5f20\u4e09", "\u5f20\u4e09"),
    ("with-digit-suffix", "\u674e\u56db 2", "\u674e\u56db 2"),
    ("empty", "   ", NAME_INVALID),
    ("digits-only", "123456", NAME_INVALID),
    ("too-long", "N" * 51, NAME_INVALID),
]


@pytest.mark.parametrize("case_id,raw,expected", EMAIL_CASES, ids=[c[0] for c in EMAIL_CASES])
def test_normalize_email(case_id: str, raw: str, expected: str) -> None:
    if expected == EMAIL_INVALID:
        with pytest.raises(ContactValidationError) as excinfo:
            normalize_email(raw)
        assert excinfo.value.code == EMAIL_INVALID
    else:
        assert normalize_email(raw) == expected


@pytest.mark.parametrize("case_id,raw,expected", NAME_CASES, ids=[c[0] for c in NAME_CASES])
def test_normalize_name(case_id: str, raw: str, expected: str) -> None:
    if expected == NAME_INVALID:
        with pytest.raises(ContactValidationError) as excinfo:
            normalize_name(raw)
        assert excinfo.value.code == NAME_INVALID
    else:
        assert normalize_name(raw) == expected


# ------------------------------------------------- reuse seam (dedupe/lead)


def test_dedupe_key_is_stable_across_input_spellings() -> None:
    a = dedupe_key(mobile="+86 138-0000-0001")
    b = dedupe_key(mobile="0086 138 0000 0001")
    c = dedupe_key(mobile="13800000001")
    assert a == b == c


def test_dedupe_key_is_stable_for_email_case() -> None:
    assert dedupe_key(email="Ops@Example.TEST") == dedupe_key(email="ops@example.test")


def test_dedupe_key_rejects_payload_without_channel() -> None:
    with pytest.raises(ValueError):
        dedupe_key()


def test_prepare_lead_normalizes_and_adds_key() -> None:
    prepared = prepare_lead(
        {
            "name": "  contact   c ",
            "mobile": "+86 (138) 0000-0001",
            "email": "Contact.C@Example.TEST",
            "member_identity": "staff",
        }
    )
    assert prepared["name"] == "contact c"
    assert prepared["mobile"] == "+8613800000001"
    assert prepared["email"] == "contact.c@example.test"
    assert prepared["member_identity"] == "staff"
    assert len(prepared["dedupe_key"]) == 32


def test_prepare_lead_surfaces_the_same_error_codes() -> None:
    with pytest.raises(ContactValidationError) as excinfo:
        prepare_lead({"name": "lead person", "mobile": "0571-55500001"})
    assert excinfo.value.code == MOBILE_INVALID


def test_normalize_contact_leaves_absent_fields_at_defaults() -> None:
    normalized = normalize_contact({"name": "Only Name"})
    assert normalized.name == "Only Name"
    assert normalized.mobile == ""
    assert normalized.email == ""
    assert normalized.member_identity == "customer"
    assert normalized.company_id is None


# ------------------------------------------- transaction / atomicity guard


def test_failed_second_primary_leaves_the_incumbent_primary(client, headers, company_id):
    incumbent = client.post(
        "/api/v1/crm/contacts",
        json={
            "name": "Atomic Incumbent",
            "mobile": "13800000101",
            "member_identity": "primary",
            "company_id": company_id,
        },
        headers=headers,
    ).json()["contact"]

    broken = client.post(
        "/api/v1/crm/contacts",
        json={
            "name": "Atomic Rival",
            "mobile": "0571-55500001",
            "member_identity": "primary",
            "company_id": company_id,
        },
        headers=headers,
    )
    assert broken.status_code == 422

    reread = client.get("/api/v1/crm/contacts/" + incumbent["id"], headers=headers)
    assert reread.json()["member_identity"] == "primary"


def test_staff_with_company_does_not_touch_the_primary(client, headers, company_id):
    primary = client.post(
        "/api/v1/crm/contacts",
        json={
            "name": "Untouched Primary",
            "mobile": "13800000111",
            "member_identity": "primary",
            "company_id": company_id,
        },
        headers=headers,
    ).json()["contact"]

    staff = client.post(
        "/api/v1/crm/contacts",
        json={
            "name": "Just Staff",
            "mobile": "13800000112",
            "member_identity": "staff",
            "company_id": company_id,
        },
        headers=headers,
    )
    assert staff.status_code == 201
    assert staff.json()["demoted_contact_id"] is None

    reread = client.get("/api/v1/crm/contacts/" + primary["id"], headers=headers)
    assert reread.json()["member_identity"] == "primary"

# ---------------------------------------------- error-message hygiene (safety)


def test_error_message_truncates_and_escapes_input() -> None:
    """An echoed input must not bloat the body or forge a log line."""
    hostile = "1" + ("a" * 5000)
    with pytest.raises(ContactValidationError) as excinfo:
        normalize_mobile(hostile)
    message = excinfo.value.message
    assert len(message) < 200
    assert hostile not in message
    assert "chars)" in message

    control = "1380000\n0001\x00tail"
    with pytest.raises(ContactValidationError) as escaped:
        normalize_mobile(control)
    escaped_message = escaped.value.message
    assert "\n" not in escaped_message.replace("\\n", "")
    assert "\x00" not in escaped_message
    assert "\\n" in escaped_message or "\\x00" in escaped_message
