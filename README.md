# Member-space CRM - contact normalization slice (S2-CRM-018)

A runnable slice of the member-space CRM core objects: contact mobile / e-mail /
name normalization, the membership identity rules, and the primary-contact
hand-over. It ships the FastAPI endpoints, the SQLAlchemy 2.0 models, an Alembic
migration and the test suite that reproduces every acceptance criterion.

Stack: Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16 (pgvector).
Tests run on SQLite in-memory; no database server, no Redis and no network
call are needed to reproduce any result in this repository.

## Quick start

```bash
python -m pip install -r requirements.txt
python -m pytest -q                     # 93 tests, all green
python scripts/collect_evidence.py      # regenerates evidence/*.log
python scripts/check_migration.py       # alembic upgrade head + downgrade base
python -m crm                           # optional demo API on the default uvicorn port
```

`python -m crm` binds to port 8000 of the loopback interface unless
`CRM_HOST` / `CRM_PORT` are set. The demo uses an SQLite in-memory database so
it starts with no infrastructure.

## Layout

| Path | Purpose |
| --- | --- |
| `crm/validation/contact.py` | All normalization rules: `normalize_mobile`, `normalize_email`, `normalize_name`, `normalize_contact` |
| `crm/services/contact.py` | `ContactService`: create / update inside one transaction, membership rules, primary hand-over |
| `crm/app.py` | FastAPI application and the contact / company endpoints |
| `crm/models.py` | `Company`, `Contact` (id, org_id, site_id, created_at, created_by, updated_at, deleted_at) |
| `crm/integrations/lead_sync.py` | Reuse point: lead import + de-duplication key built from the normalized values |
| `alembic/versions/0001_crm_contact.py` | Initial migration, including the one-primary-per-company partial unique index |
| `tests/` | Parameterized unit tests and endpoint tests |
| `evidence/` | Real command output logs used as delivery evidence |

## Rule table

| Field | Input sample | Normalized result | Error code (HTTP) |
| --- | --- | --- | --- |
| mobile | `138 0013 8000` | `+8613800138000` | - |
| mobile | `(138) 0013-8000` | `+8613800138000` | - |
| mobile | `+86 138 0013 8000` | `+8613800138000` | - |
| mobile | `0086-138-0013-8000` | `+8613800138000` | - |
| mobile | `8613800138000` | `+8613800138000` | - |
| mobile | `+1 415 555 0100` | `+14155550100` | - |
| mobile | `0571-88888888` (landline) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `1380013800` (10 digits) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `138001380001` (12 digits) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `abc13800138000` (letters) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `+1234567` (7 digits) | rejected | `CRM_MOBILE_INVALID` (422) |
| email | `  Zhang.San@Example.COM  ` | `zhang.san@example.com` | - |
| email | `user@example` (no TLD) | rejected | `CRM_EMAIL_INVALID` (422) |
| email | 121+ characters | rejected | `CRM_EMAIL_INVALID` (422) |
| name | `  Zhang    San  ` | `Zhang San` | - |
| name | `123456` (all digits) | rejected | `CRM_NAME_INVALID` (422) |
| name | 51 characters | rejected | `CRM_NAME_INVALID` (422) |
| contact | `mobile` and `email` both empty | rejected | `CRM_CONTACT_NO_CHANNEL` (422) |
| member_identity | `primary` / `staff` without `company_id` | rejected | `CRM_COMPANY_REQUIRED` (422) |
| member_identity | second `primary` in the same company | previous primary becomes `staff`, response carries `demoted_contact_id` | - |
| member_identity | `primary` with a new `company_id` | rejected | `CRM_PRIMARY_CONTACT_LOCKED` (409) |

### Mobile normalization in detail

1. Surrounding whitespace is trimmed; spaces, hyphens, parentheses (ASCII and
   full width), ideographic space and zero-width characters are stripped.
2. A number containing Latin letters is rejected immediately.
3. A number starting with `+` is international: it must carry 8-15 digits and
   is returned as `+` plus those digits. `+86` followed by a valid mainland
   body is normalized to the mainland E.164 form.
4. `0086` and a bare `86` prefix are stripped, then the remainder must be a
   mainland mobile (11 digits, leading `1`, second digit 3-9) and becomes
   `+86` plus the 11 digits.
5. Anything else - a landline, a wrong length, a stray `+` - is rejected with
   `CRM_MOBILE_INVALID`.
6. No library is required: the rules are plain regular expressions and string
   handling. `phonenumbers` is not used, so behavior is identical on every
   machine and fully offline.

### Membership rules in detail

* `member_identity` is `primary`, `staff` or `customer`; `primary` and `staff`
  require a `company_id` that belongs to the same organisation.
* Promoting a contact to `primary` (on create or update) demotes the current
  primary of that company to `staff` in the same transaction, and the response
  returns its id as `demoted_contact_id`.
* A `primary` contact cannot be moved to another company directly: the request
  fails with `CRM_PRIMARY_CONTACT_LOCKED` (409). Hand the primary role over
  inside the current company first, then change `company_id`.
* A partial unique index (`uq_crm_contact_primary_per_company`) enforces at
  most one live primary per company at the database level.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/crm/companies` | create a member company |
| POST | `/api/v1/crm/contacts` | create a contact (201) |
| PATCH | `/api/v1/crm/contacts/{id}` | update a contact |
| GET | `/api/v1/crm/contacts/{id}` | read one contact |
| GET | `/api/v1/crm/contacts` | list contacts of the scope |
| GET | `/health` | liveness probe |

Errors always use the same envelope:

```json
{"error": {"code": "CRM_CONTACT_NO_CHANNEL", "message": "mobile and email must not both be empty", "field": "mobile"}}
```

Tenant scope (`org_id`, `site_id`, acting user) is read from the `X-Org-Id`,
`X-Site-Id` and `X-Actor` headers with development defaults, so the slice runs
without an identity provider. In the integrated platform these values come from
the verified token; that is the single header seam to replace.

## Reuse from leads and de-duplication

`crm/integrations/lead_sync.py` consumes the same functions:

```python
from crm.integrations.lead_sync import prepare_lead, dedupe_key

prepare_lead({"name": "  Wang   Fang ", "mobile": "+86 (138) 0013-8090"})
# -> {"name": "Wang Fang", "mobile": "+8613800138090", ..., "dedupe_key": "..."}

dedupe_key(mobile="+86 138-0013-8000") == dedupe_key(mobile="13800138000")  # True
```

Because both spellings collapse to the same E.164 value, the de-duplication
matcher sees one key instead of two.

## Tests

```bash
python -m pytest -q
# 93 passed
```

| File | Coverage |
| --- | --- |
| `tests/test_mobile_normalization.py` | 40 parameterized mobile cases (AC1) plus a guard that the 8 required classes stay covered |
| `tests/test_contact_api.py` | AC2 demotion + `demoted_contact_id`, AC3 `CRM_CONTACT_NO_CHANNEL`, AC4 lower-cased e-mail, membership rules, field rules |
| `tests/test_contact_rules.py` | e-mail and name tables, the lead / de-duplication reuse seam, transaction atomicity |
| `tests/test_server_smoke.py` | the real ASGI app boots and serves `/health` |

The mobile table has 40 rows: 25 accepted and 15 rejected, and it covers
spaces, hyphens, `+86`, `0086`, the bare `86` prefix, landlines, wrong lengths
and foreign numbers. `python scripts/mobile_cases.py` prints the whole table
with the observed result per row.

## Database and migrations

Production uses PostgreSQL 16 with pgvector enabled. The connection string is
read from the environment only:

```bash
export CRM_DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:<port>/<database>"
python -m alembic upgrade head
```

The migration creates `crm_company` and `crm_contact` with the platform audit
columns, the membership check constraint and the partial unique index, and it
runs `CREATE EXTENSION IF NOT EXISTS vector` on PostgreSQL. `scripts/check_migration.py`
exercises `upgrade head` and `downgrade base` against a temporary SQLite file so
the migration can be verified without a server; its output is in
`evidence/alembic-migration.log`.

No credential is stored in this repository: the URL comes from the environment,
`alembic.ini` leaves `sqlalchemy.url` empty, and `.gitignore` excludes local
databases and virtual environments.

## Evidence

| File | Content |
| --- | --- |
| `evidence/pytest-quiet.log` | `python -m pytest -q` -> 93 passed, exit 0 |
| `evidence/pytest-api-verbose.log` | 19 endpoint tests with names and PASSED markers |
| `evidence/pytest-collect.log` | 92 node ids + `test_health_endpoint_responds_ok` |
| `evidence/mobile-cases.log` | all 40 mobile cases with expected and observed values |
| `evidence/alembic-migration.log` | upgrade / downgrade transcript |
| `evidence/totals.json` | machine-readable counts used in the delivery text |
