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
python -m pytest -q                     # 105 tests, all green
python scripts/collect_evidence.py      # regenerates evidence/*.log
python scripts/check_migration.py       # alembic upgrade head + downgrade base
python -m crm                           # optional local API, address from CRM_HOST / CRM_PORT
python scripts/demo_requests.py         # needs CRM_DEMO_BASE_URL / CRM_DEMO_ORG_ID / CRM_DEMO_SITE_ID
```

`python -m crm` takes its bind address from `CRM_HOST` / `CRM_PORT`; no address
is baked into the source tree. The demo uses an SQLite in-memory database so it
starts with no infrastructure.

## Layout

| Path | Purpose |
| --- | --- |
| `crm/validation/contact.py` | All normalization rules: `normalize_mobile`, `normalize_email`, `normalize_name`, `normalize_contact` |
| `crm/services/contact.py` | `ContactService`: create / update inside one transaction, membership rules, primary hand-over |
| `crm/app.py` | FastAPI application and the contact / company endpoints |
| `crm/models.py` | `Company`, `Contact` (id, org_id, site_id, created_at, created_by, updated_at, deleted_at) |
| `crm/integrations/lead_sync.py` | Reuse point: lead import + de-duplication key built from the normalized values |
| `alembic/versions/0001_crm_contact.py` | Initial migration, including the one-primary-per-company partial unique index |
| `scripts/demo_requests.py` | The only demo entry point: takes the base URL and `X-Org-Id` / `X-Site-Id` from the environment, exits 2 when any of the three is unset |
| `tests/` | Parameterized unit tests and endpoint tests |
| `evidence/` | Real command output logs used as delivery evidence |

## Rule table

| Field | Input sample | Normalized result | Error code (HTTP) |
| --- | --- | --- | --- |
| mobile | `138 0000 0001` | `+8613800000001` | - |
| mobile | `(138) 0000-0001` | `+8613800000001` | - |
| mobile | `+86 138 0000 0001` | `+8613800000001` | - |
| mobile | `0086-138-0000-0001` | `+8613800000001` | - |
| mobile | `8613800000001` | `+8613800000001` | - |
| mobile | `+1 202 555 0100` | `+12025550100` | - |
| mobile | `0571-55500001` (landline) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `1380000000` (10 digits) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `138000000001` (12 digits) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `abc13800000001` (letters) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `138 0000 0000` (second digit 0) | rejected | `CRM_MOBILE_INVALID` (422) |
| mobile | `+1234567` (7 digits) | rejected | `CRM_MOBILE_INVALID` (422) |
| email | `  Contact.A@Example.TEST  ` | `contact.a@example.test` | - |
| email | `user@example` (no TLD) | rejected | `CRM_EMAIL_INVALID` (422) |
| email | 121+ characters | rejected | `CRM_EMAIL_INVALID` (422) |
| name | `  contact   a  ` | `contact a` | - |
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
6. If the optional offline `phonenumbers` package is installed, a mainland
   body is first confirmed by `crm/validation/mobile_library.py` and its E.164
   answer is used; without the package the rules in 1-5 decide. Both paths are
   offline: the adapter never opens a socket, and the contract (E.164 or 422
   `CRM_MOBILE_INVALID`) is identical either way.
7. An echoed value in an error message is rendered through `_brief`: it is
   `repr`-escaped and cut to 40 characters plus a `(+N chars)` suffix, so a
   hostile 5000-character payload can neither inflate the response body nor
   smuggle a raw newline into it.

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

### Tenant scope is fail-closed

`crm/deps.py::get_scope` resolves `org_id`, `site_id` and the acting user from
the `X-Org-Id`, `X-Site-Id` and `X-Actor` headers that the gateway injects after
it verifies the caller token. It never invents a tenant:

| Request | Result |
| --- | --- |
| no `X-Org-Id` / `X-Site-Id`, or a blank one | `401 CRM_SCOPE_REQUIRED` (the response names every missing header) |
| header present but not a UUID | `401 CRM_SCOPE_INVALID` |
| both headers valid | request proceeds in that tenant |

There is no unconditional fallback: no environment variable, flag or build
mode can supply a tenant. The lookup only ever reads the request headers, so a
misconfigured gateway fails closed instead of writing into a shared tenant, and
setting any variable cannot widen the scope. The test fixtures send the headers
explicitly; a manual walk-through uses `scripts/demo_requests.py`, which reads
`CRM_DEMO_BASE_URL` / `CRM_DEMO_ORG_ID` / `CRM_DEMO_SITE_ID` and injects the two
scope values as request headers - it refuses to run when any of the three is
unset, and no default tenant or default address exists anywhere in the tree.

## Reuse from leads and de-duplication

`crm/integrations/lead_sync.py` consumes the same functions:

```python
from crm.integrations.lead_sync import prepare_lead, dedupe_key

prepare_lead({"name": "  contact   c ", "mobile": "+86 (138) 0000-0001"})
# -> {"name": "contact-c", "mobile": "+8613800000091", ..., "dedupe_key": "..."}

dedupe_key(mobile="+86 138-0000-0001") == dedupe_key(mobile="13800000001")  # True
```

Because both spellings collapse to the same E.164 value, the de-duplication
matcher sees one key instead of two.

## Tests

```bash
python -m pytest -q
# 105 passed
```

| File | Coverage |
| --- | --- |
| `tests/test_mobile_normalization.py` | 40 parameterized mobile cases (AC1) plus a guard that the 8 required classes stay covered |
| `tests/test_contact_api.py` | AC2 demotion + `demoted_contact_id`, AC3 `CRM_CONTACT_NO_CHANNEL`, AC4 lower-cased e-mail, membership rules, field rules |
| `tests/test_contact_rules.py` | e-mail and name tables, the lead / de-duplication reuse seam, transaction atomicity, truncation and escaping of echoed input in error messages |
| `tests/test_scope.py` | tenant scope is fail-closed: missing / blank / partial / malformed headers, plus a regression lock that no environment variable can supply a tenant |
| `tests/test_server_smoke.py` | the real ASGI app boots and serves `/health` |

The mobile table has 40 rows: 25 accepted and 15 rejected, and it covers
spaces, hyphens, `+86`, `0086`, the bare `86` prefix, landlines, wrong lengths
and foreign numbers. `python scripts/mobile_cases.py` prints the whole table
with the observed result per row.

## Offline self-check

`selfcheck.py` lives in the repository root and replays the same 40-row mobile
table in one command, so the acceptance criterion can be verified offline:

```bash
pip install -r requirements.txt
python selfcheck.py
# SELFCHECK OK: 40 cases, 25 accepted, 15 rejected
```

Only the runtime requirements are needed: the script reads `MOBILE_CASES` and
`AC1_EIGHT_CLASSES` from `crm/mobile_cases.py`, which imports nothing but
`crm.errors`. It never imports a test module, so pytest is not required.

## Database and migrations

Production uses PostgreSQL 16 with pgvector enabled. The connection string is
read from the environment only:

```bash
export CRM_DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:<port>/<database>"
python -m alembic upgrade head
```

The migration creates `crm_company` and `crm_contact` with the platform audit
columns, the membership check constraint and the partial unique index. It does
**not** create the `vector` extension: those two tables have no vector column,
pgvector is part of the platform baseline, and `CREATE EXTENSION` needs
SUPERUSER/CREATEDB, so the migration only needs table and index rights on an
existing database. `scripts/check_migration.py` exercises `upgrade head` and
`downgrade base` against a temporary SQLite file so the migration can be
verified without a server; its output is in `evidence/alembic-migration.log`.

No credential is stored in this repository: the URL comes from the environment,
`alembic.ini` leaves `sqlalchemy.url` empty, and `.gitignore` excludes local
databases and virtual environments.

## Data and anonymization

Everything in this repository is constructed for the test suite:

* names are labels such as `contact a`, `contact b`, `demo member co`;
* e-mail addresses use the reserved `.test` TLD (`contact.a@example.test`);
* mainland mobile samples live in the `138 0000 000x` block and foreign samples
  in the reserved `+1 202 555 01xx` and `+44 7700 9001xx` ranges;
* landline samples use `0571-5550 000x`.

`evidence/` contains command transcripts only: the command line, the exit code,
pytest node ids and counters. No real personal data, no customer name and no
machine-specific path appear in the logs (`scripts/collect_evidence.py` rewrites
the local repository path to `<repo>` before writing).

## Evidence

| File | Content |
| --- | --- |
| `evidence/pytest-quiet.log` | `python -m pytest -q` -> 105 passed, exit 0 |
| `evidence/pytest-api-verbose.log` | 20 endpoint tests with names and PASSED markers |
| `evidence/pytest-collect.log` | 105 node ids including `test_health_endpoint_responds_ok` |
| `evidence/scope.log` | tenant scope on the live app: no headers, blank headers, partial headers, bad UUID, and the retired bypass switch set - all rejected; `RESULT: OK` |
| `evidence/safety.log` | hostile input echoed back truncated and escaped, `RESULT: OK` |
| `evidence/mobile-cases.log` | all 40 mobile cases with expected and observed values |
| `evidence/alembic-migration.log` | upgrade / downgrade transcript |
| `evidence/totals.json` | machine-readable counts used in the delivery text |
