"""Parameterized mobile normalization cases (AC1) and channel rules (AC3).

Every row asserts either the expected normalized value or the expected
rejection code; the eight classes named by AC1 are tagged in the id so the
coverage is visible in the pytest output:
  spaces, hyphens, plus86-prefix, dial-0086, prefix-86, landline,
  too-short, foreign-number.
"""
from __future__ import annotations

import pytest

from crm.errors import MOBILE_INVALID, ContactValidationError
from crm.validation.contact import normalize_mobile

# (id, raw input, expected) where expected is either an E.164 string or the
# error code the normalizer must raise.
MOBILE_CASES = [
    # --- spaces: separators only, mainland 11-digit body
    ("spaces", "138 0013 8000", "+8613800138000"),
    ("spaces-full-width", "\u200b138\u30000013\u30008000", "+8613800138000"),
    # --- hyphens / parentheses
    ("hyphens", "138-0013-8000", "+8613800138000"),
    ("hyphens-parens-mixed", "(138) 0013-8000", "+8613800138000"),
    # --- +86 prefix
    ("plus86-prefix", "+8613800138000", "+8613800138000"),
    ("plus86-spaced", "+86 138 0013 8000", "+8613800138000"),
    ("plus86-parens", "+86 (138) 0013-8000", "+8613800138000"),
    # --- 0086 dial prefix
    ("dial-0086", "008613800138000", "+8613800138000"),
    ("dial-0086-spaced", "0086 138 0013 8000", "+8613800138000"),
    ("dial-0086-hyphen", "0086-138-0013-8000", "+8613800138000"),
    # --- bare 86 prefix
    ("prefix-86", "8613800138000", "+8613800138000"),
    ("prefix-86-spaced", "86 138 0013 8000", "+8613800138000"),
    # --- plain mainland, all accepted second digits
    ("plain-13x", "13800138000", "+8613800138000"),
    ("plain-15x", "15900001111", "+8615900001111"),
    ("plain-17x", "17012345678", "+8617012345678"),
    ("plain-19x", "19912345678", "+8619912345678"),
    ("plain-14x", "14512345678", "+8614512345678"),
    ("plain-16x", "16612345678", "+8616612345678"),
    ("plain-18x", "18812345678", "+8618812345678"),
    # --- mainland, leading/trailing whitespace is trimmed
    ("trimmed", "  13800138000  ", "+8613800138000"),
    # --- foreign numbers: must start with +, 8-15 digits, digits kept
    ("foreign-number-us", "+1 415 555 0100", "+14155550100"),
    ("foreign-number-uk", "+44 20 7946 0958", "+442079460958"),
    ("foreign-number-jp", "+81-90-1234-5678", "+819012345678"),
    ("foreign-number-sg-min", "+6580001234", "+6580001234"),
    ("foreign-number-15-digits", "+123456789012345", "+123456789012345"),
    # --- landline: rejected
    ("landline", "0571-88888888", MOBILE_INVALID),
    ("landline-beijing", "010-65432100", MOBILE_INVALID),
    ("landline-e164", "+8657188888888", MOBILE_INVALID),
    # --- wrong length: rejected
    ("too-short", "1380013800", MOBILE_INVALID),
    ("too-long", "138001380001", MOBILE_INVALID),
    ("too-short-ten", "138001380", MOBILE_INVALID),
    ("foreign-too-short", "+1234567", MOBILE_INVALID),
    ("foreign-too-long", "+1234567890123456", MOBILE_INVALID),
    ("prefix-86-wrong-body", "861380013800", MOBILE_INVALID),
    # --- letters: rejected
    ("letters", "abc13800138000", MOBILE_INVALID),
    ("letters-foreign", "+1 415 ABC 0100", MOBILE_INVALID),
    # --- empty / structural junk: rejected
    ("empty", "", MOBILE_INVALID),
    ("separators-only", "---", MOBILE_INVALID),
    ("double-plus", "++8613800138000", MOBILE_INVALID),
    ("plus-not-leading", "13800138000+86", MOBILE_INVALID),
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
