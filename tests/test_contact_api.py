"""Endpoint tests: AC2 (demotion + demoted_contact_id), AC3 (no channel),
AC4 (lower-cased e-mail), plus the membership rules on POST and PATCH."""
from __future__ import annotations

import uuid

from crm.errors import (
    COMPANY_REQUIRED,
    EMAIL_INVALID,
    MOBILE_INVALID,
    NAME_INVALID,
    NO_CHANNEL,
    PRIMARY_LOCKED,
)

CONTACTS = "/api/v1/crm/contacts"


def _create(client, headers, **payload):
    return client.post(CONTACTS, json=payload, headers=headers)


def _patch(client, headers, contact_id, **payload):
    return client.patch(CONTACTS + "/" + str(contact_id), json=payload, headers=headers)


# ------------------------------------------------------------------ AC3


def test_create_without_channel_returns_422_no_channel(client, headers):
    response = _create(client, headers, name="No Channel Person")
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == NO_CHANNEL
    assert body["field"] == "mobile"


def test_create_with_blank_channels_returns_422_no_channel(client, headers):
    response = _create(client, headers, name="Blank Channels", mobile="  ", email="")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == NO_CHANNEL


def test_patch_clearing_both_channels_returns_422_no_channel(client, headers):
    created = _create(client, headers, name="Clear Me", mobile="13800000001")
    assert created.status_code == 201, created.text
    contact_id = created.json()["contact"]["id"]
    response = _patch(client, headers, contact_id, mobile="", email="")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == NO_CHANNEL


def test_email_only_contact_is_allowed(client, headers):
    response = _create(client, headers, name="Email Only", email="contact-d@example.test")
    assert response.status_code == 201
    assert response.json()["contact"]["mobile"] is None


# ------------------------------------------------------------------ AC4


def test_mixed_case_email_is_stored_lowercase(client, headers):
    response = _create(client,
        headers,
        name="Case Person",
        email="  Contact.A@Example.TEST  ",
    )
    assert response.status_code == 201, response.text
    contact = response.json()["contact"]
    assert contact["email"] == "contact.a@example.test"

    fetched = client.get(CONTACTS + "/" + contact["id"], headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["email"] == "contact.a@example.test"


def test_mixed_case_email_on_patch_is_stored_lowercase(client, headers):
    created = _create(client, headers, name="Case Patch", mobile="13800000002")
    contact_id = created.json()["contact"]["id"]
    response = _patch(client, headers, contact_id, email="MiXeD.CaSe@Example.TEST")
    assert response.status_code == 200, response.text
    assert response.json()["contact"]["email"] == "mixed.case@example.test"


def test_email_longer_than_120_is_rejected(client, headers):
    long_local = "a" * 110
    response = _create(client,
        headers,
        name="Long Mail",
        email=long_local + "@example.test",
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == EMAIL_INVALID


# ------------------------------------------------------------------ AC2


def test_second_primary_demotes_the_first_and_returns_demoted_id(client, headers, company_id):
    first = _create(client,
        headers,
        name="Primary One",
        mobile="13800000011",
        member_identity="primary",
        company_id=company_id,
    )
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert first_body["contact"]["member_identity"] == "primary"
    assert first_body["demoted_contact_id"] is None

    second = _create(client,
        headers,
        name="Primary Two",
        mobile="13800000012",
        member_identity="primary",
        company_id=company_id,
    )
    assert second.status_code == 201, second.text
    second_body = second.json()
    assert second_body["demoted_contact_id"] == first_body["contact"]["id"]
    assert second_body["contact"]["member_identity"] == "primary"

    reread = client.get(CONTACTS + "/" + first_body["contact"]["id"], headers=headers)
    assert reread.status_code == 200
    assert reread.json()["member_identity"] == "staff"


def test_patch_to_primary_demotes_the_incumbent(client, headers, company_id):
    incumbent = _create(client,
        headers,
        name="Incumbent",
        mobile="13800000021",
        member_identity="primary",
        company_id=company_id,
    ).json()["contact"]
    staff = _create(client,
        headers,
        name="Promoted Staff",
        mobile="13800000022",
        member_identity="staff",
        company_id=company_id,
    ).json()["contact"]

    promoted = _patch(client, headers, staff["id"], member_identity="primary")
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["demoted_contact_id"] == incumbent["id"]

    old = client.get(CONTACTS + "/" + incumbent["id"], headers=headers).json()
    assert old["member_identity"] == "staff"


def test_primary_moved_to_another_company_is_locked(client, headers, company_id, other_company_id):
    primary = _create(client,
        headers,
        name="Locked Primary",
        mobile="13800000031",
        member_identity="primary",
        company_id=company_id,
    )
    assert primary.status_code == 201, primary.text
    contact_id = primary.json()["contact"]["id"]

    response = _patch(client, headers, contact_id, company_id=other_company_id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == PRIMARY_LOCKED

    unchanged = client.get(CONTACTS + "/" + contact_id, headers=headers).json()
    assert unchanged["company_id"] == company_id
    assert unchanged["member_identity"] == "primary"


def test_handover_then_move_is_allowed(client, headers, company_id, other_company_id):
    primary = _create(client,
        headers,
        name="Handover Primary",
        mobile="13800000041",
        member_identity="primary",
        company_id=company_id,
    ).json()["contact"]
    successor = _create(client,
        headers,
        name="Successor",
        mobile="13800000042",
        member_identity="staff",
        company_id=company_id,
    ).json()["contact"]

    asserted = _patch(client, headers, successor["id"], member_identity="primary")
    assert asserted.status_code == 200
    demoted = _patch(client, headers, primary["id"], member_identity="staff")
    assert demoted.status_code == 200, demoted.text

    moved = _patch(client, headers, primary["id"], company_id=other_company_id)
    assert moved.status_code == 200, moved.text
    assert moved.json()["contact"]["company_id"] == other_company_id


def test_primary_and_staff_require_company(client, headers):
    for identity in ("primary", "staff"):
        for verb in ("post", "patch"):
            if verb == "post":
                response = _create(client,
                    headers,
                    name="No Company " + identity,
                    mobile="13800000051",
                    member_identity=identity,
                )
            else:
                created = _create(client,
                    headers,
                    name="No Company patch " + identity,
                    mobile="13800000052",
                ).json()["contact"]
                response = _patch(client, headers, created["id"], member_identity=identity)
            assert response.status_code == 422, (identity, verb, response.text)
            assert response.json()["error"]["code"] == COMPANY_REQUIRED


def test_customer_identity_does_not_need_company(client, headers):
    response = _create(client, headers, name="Plain Customer", mobile="13800000061")
    assert response.status_code == 201
    assert response.json()["contact"]["member_identity"] == "customer"


# ------------------------------------------------------- field rules


def test_landline_mobile_is_rejected_on_create(client, headers):
    response = _create(client, headers, name="Landline", mobile="0571-55500001")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == MOBILE_INVALID


def test_mobile_is_normalized_on_create_and_patch(client, headers):
    created = _create(client, headers, name="Format Me", mobile="+86 138-0000-0001")
    assert created.status_code == 201
    assert created.json()["contact"]["mobile"] == "+8613800000001"
    contact_id = created.json()["contact"]["id"]

    patched = _patch(client, headers, contact_id, mobile="0086 138 0000 0001")
    assert patched.status_code == 200
    assert patched.json()["contact"]["mobile"] == "+8613800000001"


def test_digit_only_name_is_rejected_on_both_paths(client, headers):
    response = _create(client, headers, name="123456", mobile="13800000081")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == NAME_INVALID

    created = _create(client, headers, name="Good Name", mobile="13800000071")
    patched = _patch(client, headers, created.json()["contact"]["id"], name="987654")
    assert patched.status_code == 422
    assert patched.json()["error"]["code"] == NAME_INVALID


def test_name_is_trimmed_and_whitespace_collapsed(client, headers):
    response = _create(client,
        headers,
        name="  contact   a  ",
        mobile="13800000091",
    )
    assert response.status_code == 201
    assert response.json()["contact"]["name"] == "contact a"


def test_name_longer_than_50_is_rejected(client, headers):
    response = _create(client, headers, name="N" * 51, mobile="13800000092")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == NAME_INVALID


def test_unknown_contact_returns_404(client, headers):
    response = _patch(client, headers, uuid.uuid4(), name="Ghost")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CRM_CONTACT_NOT_FOUND"
