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
from crm.validation.contact import normalize_mobile

CN = "+8613800000001"

# (id, raw input, expected) where expected is either an E.164 string or the
# error code the normalizer must raise.
MOBILE_CASES = [
    # --- spaces: separators only, mainland 11-digit body
    ("spaces", "138 0000 0001", CN),
    ("spaces-full-width", "\u200b138\u30000000\u30000001", CN),
    # --- hyphens / parentheses
    ("hyphens", "138-0000-0001", CN),
    ("hyphens-parens-mixed", "(138) 0000-0001", CN),
    # --- +86 prefix
    ("plus86-prefix", "+8613800000001", CN),
    ("plus86-spaced", "+86 138 0000 0001", CN),
    ("plus86-parens", "+86 (138) 0000-0001", CN),
    # --- 0086 dial prefix
    ("dial-0086", "008613800000001", CN),
    ("dial-0086-spaced", "0086 138 0000 0001", CN),
    ("dial-0086-hyphen", "0086-138-0000-0001", CN),
    # --- bare 86 prefix
    ("prefix-86", "8613800000001", CN),
    ("prefix-86-spaced", "86 138 0000 0001", CN),
    # --- plain mainland, every accepted second digit
    ("plain-13x", "13800000001", CN),
    ("plain-15x", "15900000001", "+8615900000001"),
    ("plain-17x", "17000000001", "+8617000000001"),
    ("plain-19x", "19900000001", "+8619900000001"),
    ("plain-14x", "14500000001", "+8614500000001"),
    ("plain-16x", "16600000001", "+8616600000001"),
    ("plain-18x", "18800000001", "+8618800000001"),
    # --- mainland, leading/trailing whitespace is trimmed
    ("trimmed", "  13800000001  ", CN),
    # --- foreign numbers: must start with +, 8-15 digits, digits kept
    ("foreign-number-us", "+1 202 555 0100", "+12025550100"),
    ("foreign-number-uk", "+44 7700 900123", "+447700900123"),
    ("foreign-number-jp", "+81-90-1234-0000", "+819012340000"),
    ("foreign-number-sg-min", "+6580001234", "+6580001234"),
    ("foreign-number-15-digits", "+123456789012345", "+123456789012345"),
    # --- landline: rejected
    ("landline", "0571-55500001", MOBILE_INVALID),
    ("landline-beijing", "010-55500002", MOBILE_INVALID),
    ("landline-e164", "+8657155500001", MOBILE_INVALID),
    # --- wrong length: rejected
    ("too-short", "1380000000", MOBILE_INVALID),
    ("too-long", "138000000001", MOBILE_INVALID),
    ("too-short-ten", "138000000", MOBILE_INVALID),
    ("foreign-too-short", "+1234567", MOBILE_INVALID),
    ("foreign-too-long", "+1234567890123456", MOBILE_INVALID),
    ("prefix-86-wrong-body", "861380000000", MOBILE_INVALID),
    # --- letters: rejected
    ("letters", "abc13800000001", MOBILE_INVALID),
    ("letters-foreign", "+1 202 ABC 0100", MOBILE_INVALID),
    # --- empty / structural junk: rejected
    ("empty", "", MOBILE_INVALID),
    ("separators-only", "---", MOBILE_INVALID),
    ("double-plus", "++8613800000001", MOBILE_INVALID),
    ("plus-not-leading", "13800000001+86", MOBILE_INVALID),
]

AC1_EIGHT_CLASSES = (
    "spaces",
    "hyphens",
    "plus86-prefix",
    "dial-0086",
    "prefix-86",
    "landline",
    "too-short",
    "foreign-number",
)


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
