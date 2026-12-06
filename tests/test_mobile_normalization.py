"""Parameterized mobile normalization cases (AC1) and channel rules (AC3).

Every row asserts either the expected normalized value or the expected
rejection code; the eight classes named by AC1 are tagged in the id so the
coverage is visible in the pytest output:
  spaces, hyphens, plus86-prefix, dial-0086, prefix-86, landline,
  too-short, foreign-number.

All numbers below are constructed for the test suite: mainland rows use the
138-0000-000x block, foreign rows use the reserved +1 202 555 01xx and UK
+44 7700 9001xx ranges. No real subscriber number is used.
"""
from __future__ import annotations

import pytest

from crm.errors import MOBILE_INVALID, ContactValidationError
from crm.mobile_cases import AC1_EIGHT_CLASSES, CN, MOBILE_CASES
from crm.validation.contact import normalize_mobile


def test_case_table_size_and_class_coverage() -> None:
    """Guard rail: the table must stay at 20+ rows and cover all 8 classes."""
    assert len(MOBILE_CASES) >= 20, f"only {len(MOBILE_CASES)} mobile cases"
    ids = {row[0] for row in MOBILE_CASES}
    for required in AC1_EIGHT_CLASSES:
        assert any(case_id.startswith(required) for case_id in ids), required


@pytest.mark.parametrize("case_id,raw,expected", MOBILE_CASES, ids=[r[0] for r in MOBILE_CASES])
def test_normalize_mobile(case_id: str, raw: str, expected: str) -> None:
    if expected == MOBILE_INVALID:
        with pytest.raises(ContactValidationError) as excinfo:
            normalize_mobile(raw)
        assert excinfo.value.code == MOBILE_INVALID
        assert excinfo.value.status_code == 422
    else:
        assert normalize_mobile(raw) == expected
