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
from crm.validation.contact import normalize_contact, normalize_email, normalize_name

EMAIL_CASES = [
    ("trim-and-lower", "  Foo.Bar@Example.COM  ", "foo.bar@example.com"),
    ("already-lower", "ops@member-space.test", "ops@member-space.test"),
    ("plus-tag", "Sales+Leads@Example.COM", "sales+leads@example.com"),
    ("subdomain", "A@Mail.Example.COM", "a@mail.example.com"),
    ("underscore-local", "first_last@example.com", "first_last@example.com"),
    ("hyphen-domain", "x@my-company.example", "x@my-company.example"),
    ("no-at", "not-an-email", EMAIL_INVALID),
    ("two-at", "a@@b.example", EMAIL_INVALID),
    ("empty-domain", "user@", EMAIL_INVALID),
    ("empty-local", "@example.com", EMAIL_INVALID),
    ("space-inside", "user name@example.com", EMAIL_INVALID),
    ("no-tld", "user@example", EMAIL_INVALID),
    ("double-dot", "user@example..com", EMAIL_INVALID),
    ("bad-domain-label", "user@-example.com", EMAIL_INVALID),
    ("numeric-tld", "user@example.123", EMAIL_INVALID),
    ("too-long", "a" * 110 + "@example.com", EMAIL_INVALID),
]

NAME_CASES = [
    ("trim", "  Li Ming  ", "Li Ming"),
    ("collapse", "Li     Ming", "Li Ming"),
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
    a = dedupe_key(mobile="+86 138-0013-8000")
    b = dedupe_key(mobile="0086 138 0013 8000")
    c = dedupe_key(mobile="13800138000")
    assert a == b == c


def test_dedupe_key_is_stable_for_email_case() -> None:
    assert dedupe_key(email="Ops@Example.COM") == dedupe_key(email="ops@example.com")


def test_dedupe_key_rejects_payload_without_channel() -> None:
    with pytest.raises(ValueError):
        dedupe_key()


def test_prepare_lead_normalizes_and_adds_key() -> None:
    prepared = prepare_lead(
        {
            "name": "  Wang   Fang ",
            "mobile": "+86 (138) 0013-8090",
            "email": "Wang.Fang@Example.COM",
            "member_identity": "staff",
        }
    )
    assert prepared["name"] == "Wang Fang"
    assert prepared["mobile"] == "+8613800138090"
    assert prepared["email"] == "wang.fang@example.com"
    assert prepared["member_identity"] == "staff"
    assert len(prepared["dedupe_key"]) == 32


def test_prepare_lead_surfaces_the_same_error_codes() -> None:
    with pytest.raises(ContactValidationError) as excinfo:
        prepare_lead({"name": "Lead Person", "mobile": "0571-88888888"})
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
            "mobile": "13800138100",
            "member_identity": "primary",
            "company_id": company_id,
        },
        headers=headers,
    ).json()["contact"]

    broken = client.post(
        "/api/v1/crm/contacts",
        json={
            "name": "Atomic Rival",
            "mobile": "0571-88888888",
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
            "mobile": "13800138110",
            "member_identity": "primary",
            "company_id": company_id,
        },
        headers=headers,
    ).json()["contact"]

    staff = client.post(
        "/api/v1/crm/contacts",
        json={
            "name": "Just Staff",
            "mobile": "13800138111",
            "member_identity": "staff",
            "company_id": company_id,
        },
        headers=headers,
    )
    assert staff.status_code == 201
    assert staff.json()["demoted_contact_id"] is None

    reread = client.get("/api/v1/crm/contacts/" + primary["id"], headers=headers)
    assert reread.json()["member_identity"] == "primary"
