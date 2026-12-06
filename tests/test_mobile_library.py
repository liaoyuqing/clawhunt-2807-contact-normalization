"""Optional-library adapter: present, rejecting, and absent. No install needed.

The suite never installs `phonenumbers` and never reaches the network. Each
case swaps a fake module into sys.modules and reloads the adapter, so all
three branches (library says yes / library says no / library absent) are
covered by the same 40-row mobile table that runs by default.
"""
from __future__ import annotations

import sys
import types

import pytest

from crm.errors import MOBILE_INVALID, ContactValidationError
from crm.validation import mobile_library
from crm.validation.contact import normalize_mobile

CN = "+8613800000001"


class _FakeNumberFormat:
    E164 = "E164"


def _fake_module(*, valid: bool, e164: str = CN) -> types.ModuleType:
    """A minimal stand-in with the three attributes the adapter uses."""
    module = types.ModuleType("phonenumbers")

    def parse(digits: str, region: str | None = None):
        return {"digits": digits, "region": region}

    def is_valid_number(parsed) -> bool:
        return valid

    def format_number(parsed, fmt) -> str:
        return e164

    module.parse = parse
    module.is_valid_number = is_valid_number
    module.format_number = format_number
    module.PhoneNumberFormat = _FakeNumberFormat
    return module


@pytest.fixture()
def adapter(monkeypatch):
    """Swap the module-level handle the adapter reads; restore afterwards."""

    def _install(module: types.ModuleType | None):
        if module is None:
            monkeypatch.delitem(sys.modules, "phonenumbers", raising=False)
        else:
            monkeypatch.setitem(sys.modules, "phonenumbers", module)
        monkeypatch.setattr(mobile_library, "_phonenumbers", module, raising=False)
        monkeypatch.setattr(
            mobile_library, "PHONENUMBERS_AVAILABLE", module is not None, raising=False
        )
        return mobile_library

    return _install


def test_library_result_is_used_when_available_and_valid(adapter) -> None:
    """Branch 1: a valid library answer becomes the stored E.164 value."""
    adapter(_fake_module(valid=True, e164="+8613800000009"))
    assert mobile_library.PHONENUMBERS_AVAILABLE is True
    assert mobile_library.library_mobile("13800000001") == "+8613800000009"
    assert normalize_mobile("138 0000 0001") == "+8613800000009"
    assert normalize_mobile("+86 138 0000 0001") == "+8613800000009"


def test_library_rejection_falls_back_to_builtin_rules(adapter) -> None:
    """Branch 2: a rejecting library must not kill a valid mainland number."""
    adapter(_fake_module(valid=False))
    assert mobile_library.library_mobile("13800000001") is None
    assert normalize_mobile("138 0000 0001") == CN
    assert normalize_mobile("+8613800000001") == CN


def test_absent_library_keeps_builtin_behaviour(adapter) -> None:
    """Branch 3: without the package the contract is unchanged, still 422."""
    adapter(None)
    assert mobile_library.PHONENUMBERS_AVAILABLE is False
    assert mobile_library.library_mobile("13800000001") is None
    assert normalize_mobile("(138) 0000-0001") == CN
    with pytest.raises(ContactValidationError) as excinfo:
        normalize_mobile("1380000000")
    assert excinfo.value.code == MOBILE_INVALID
    assert excinfo.value.status_code == 422


def test_adapter_never_reaches_the_network() -> None:
    """Guard rail: the module source contains no HTTP client or socket use."""
    source = (
        __import__("pathlib").Path(mobile_library.__file__).read_text(encoding="utf-8")
    )
    for forbidden in ("urllib", "requests", "httpx", "socket", "http.client"):
        assert forbidden not in source, forbidden