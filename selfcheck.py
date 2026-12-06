# selfcheck.py —— 直接跑仓库那张 40 条表
import sys; sys.path.insert(0, '.')
from crm.errors import MOBILE_INVALID, ContactValidationError
from crm.validation.contact import normalize_mobile, normalize_email, normalize_name
from tests.test_mobile_normalization import MOBILE_CASES, AC1_EIGHT_CLASSES

accepted = rejected = 0
for case_id, raw, expected in MOBILE_CASES:
    if expected == MOBILE_INVALID:
        try:
            normalize_mobile(raw)
        except ContactValidationError as exc:
            assert exc.status_code == 422 and exc.code == MOBILE_INVALID, case_id
            rejected += 1
        else:
            raise AssertionError('should be rejected: ' + case_id)
    else:
        assert normalize_mobile(raw) == expected, case_id
        accepted += 1

ids = [row[0] for row in MOBILE_CASES]
assert len(MOBILE_CASES) >= 20 and accepted >= 20, (len(MOBILE_CASES), accepted)
assert all(any(i.startswith(c) for i in ids) for c in AC1_EIGHT_CLASSES), 'class missing'
assert normalize_email('  A.B@Example.COM ') == 'a.b@example.com'
assert normalize_name('  Zhang   San ') == 'Zhang San'
print('SELFCHECK OK: %d cases, %d accepted, %d rejected' % (len(MOBILE_CASES), accepted, rejected))
