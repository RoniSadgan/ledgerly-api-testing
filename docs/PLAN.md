# Project plan: Ledgerly API and its test framework

This project has two parts that live in one repository:

- **Ledgerly**: a small payments REST API (FastAPI + PostgreSQL, run with Docker Compose).
- **The test framework**: a pytest project that tests Ledgerly from the outside, over HTTP and directly in the database.

The goal is a portfolio project that shows backend, data, security and API testing skills. There is no browser or UI testing anywhere in this project.

**The main rule:** the depth is in the tests. The API is the simplest thing that can be tested well. Every file, API included, must be easy to explain in a job interview.

---

## 1. Architecture

### 1.1 How the parts fit together

```
                 ┌──────────────── Docker Compose ────────────────┐
                 │                                                 │
 pytest ──HTTP──►│  ledgerly-api (FastAPI)  ──SQL──►  postgres 16  │
   │             │        :8000                          :5432     │
   │             └──────────────────────────────────────▲──────────┘
   │                                                    │
   └──────────────────── SQL (checks) ──────────────────┘

 schemathesis ──reads /openapi.json, then HTTP──► ledgerly-api
```

- The API and the database run in containers.
- The tests run on the host (or the CI runner). They talk to the API over HTTP and connect to PostgreSQL directly to check what the API wrote.
- The test framework does **not** import any API code. It treats the API as a black box, like a QA team testing a service owned by another team. Only the unit tests in `api/tests/unit` import API code.

### 1.2 Folder layout

```
ledgerly-api-testing/
├── README.md                     how to run everything
├── .env.example                  every setting with a safe dummy value
├── docker-compose.yml            api + postgres
├── pyproject.toml                ruff + pytest settings
├── docs/
│   ├── PLAN.md                   this file
│   ├── CONTRIBUTING.md           working rules for the project
│   ├── DECISIONS.md              design decisions log
│   ├── PLANTED_BUGS.md           the buggy-mode bugs and the tests that catch them
│   └── qa/
│       ├── STP.md                software test plan
│       ├── STD.md                test cases table (generated from the tests)
│       ├── STR.md                test results report (written at the end)
│       └── bugs/                 one JIRA-style bug report per planted bug
│
├── api/                          Ledgerly (the system under test)
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── schema.sql                all tables, in plain SQL; loaded when the database starts
│   ├── app/
│   │   ├── main.py               creates the app, registers routes and error handlers
│   │   ├── config.py             settings read from environment variables
│   │   ├── bugs.py               the planted bug switches (one line per bug)
│   │   ├── db.py                 opens a database connection; DbText refuses NUL in text
│   │   ├── errors.py             one error format for every failure
│   │   ├── auth.py               password hashing, JWT create/verify, "who is calling"
│   │   ├── money.py              turns "10.50" into 1050 cents and back
│   │   ├── pagination.py         page limits, and the next/prev/self links of a list
│   │   ├── url_validator.py      webhook URL checks (SSRF protection)
│   │   ├── rate_limit.py         login rate limiter
│   │   └── routes/               one file per area, with plain SQL queries:
│   │                             health, auth, accounts, transfers, webhooks, admin
│   └── tests/
│       └── unit/                 fast tests of money.py, url_validator.py, auth.py,
│                                 rate_limit.py, and the 500 handler in errors.py
│
├── tests/                        the test framework (black box)
│   ├── requirements.txt
│   ├── conftest.py               shared fixtures
│   ├── framework/
│   │   ├── config.py             BASE_URL, DATABASE_URL, admin login, JWT secret (from env)
│   │   ├── http_client.py        BaseClient: wraps httpx, attaches request/response to Allure
│   │   ├── clients/              one service object per resource:
│   │   │                         AuthClient, AccountsClient, TransfersClient,
│   │   │                         WebhooksClient, AdminClient
│   │   ├── schemas/              pydantic models of the expected responses
│   │   ├── factories.py          builds test data through the API (users, funded accounts)
│   │   ├── db.py                 DbHelper: SQL queries for checks after API calls
│   │   ├── assertions.py         assert_error(response, status, code)
│   │   ├── tokens.py             builds bad JWTs for negative tests (expired, wrong key, alg=none)
│   │   └── pagination_links.py   checks the next/prev/self links in paginated responses
│   ├── api/                      black-box API tests, one folder per area:
│   │                             auth/ accounts/ transfers/ idempotency/ history/
│   │                             webhooks/ admin/ errors/ response_time/
│   ├── authz/                    role matrix and cross-user data isolation
│   ├── db/                       ledger and data integrity checks in SQL
│   ├── security/                 JWT tampering, injection, mass assignment, rate limit, leaks
│   ├── concurrency/              parallel requests against the same account
│   ├── contract/                 Schemathesis tests from the OpenAPI spec
│   └── framework_tests/          tests for the framework's own helpers
│
├── scripts/
│   ├── check_planted_bugs.py     turns on one planted bug at a time and checks it is caught
│   ├── generate_std.py           builds docs/qa/STD.md from test names and docstrings
│   └── stability_run.sh          runs the full suite 5 times in random order
│
└── .github/workflows/
    ├── ci.yml                    normal mode only: lint, unit, API/DB tests, contract, reports
    └── planted-bugs.yml          separate, started by hand: the planted bug check
```

### 1.3 Inside the API

- No ORM and no migration tool. The tables are in `schema.sql`, and each route runs plain SQL with psycopg. A QA engineer who knows SQL can read every query.
- Each route file holds its own rules. For example, all transfer rules are in `routes/transfers.py`, top to bottom, in the order they are checked.
- A transfer runs inside one database transaction. If any rule fails, nothing is written.

---

## 2. Data model and endpoints

### 2.1 Money rules

- Amounts are stored as **integers in cents** (`bigint`). `10.50` is stored as `1050`.
- In the API, amounts are strings with at most 2 decimals, for example `"10.50"`. Floats are rejected.
- Currencies: `USD`, `EUR`, `ILS`. There is **no currency conversion**: a transfer must be between two accounts in the same currency.

### 2.2 Tables

**users**

| column | type | notes |
|---|---|---|
| id | uuid, PK | |
| email | text, unique | stored lowercase |
| password_hash | text | bcrypt |
| full_name | text | |
| role | text | `customer` or `admin` (check constraint) |
| created_at | timestamptz | |

**refresh_tokens**

| column | type | notes |
|---|---|---|
| id | uuid, PK | |
| user_id | uuid, FK users | |
| token_hash | text, unique | SHA-256 of the token; the raw token is never stored |
| expires_at | timestamptz | |
| revoked_at | timestamptz, null | set on logout |

**accounts**

| column | type | notes |
|---|---|---|
| id | uuid, PK | |
| user_id | uuid, FK users | |
| currency | text | `USD`, `EUR`, `ILS` (check constraint) |
| balance_cents | bigint | check: `>= 0` |
| status | text | `active` or `frozen` |
| created_at | timestamptz | |

Unique: one account per `(user_id, currency)`.

**transactions** (one row per deposit or transfer)

| column | type | notes |
|---|---|---|
| id | uuid, PK | |
| type | text | `deposit` or `transfer` |
| from_account_id | uuid, FK accounts, null | null for deposits |
| to_account_id | uuid, FK accounts | |
| amount_cents | bigint | check `> 0` |
| currency | text | |
| description | text, null | max 140 chars |
| created_by | uuid, FK users | |
| created_at | timestamptz | indexed |

**ledger_entries** (written once, never changed)

| column | type | notes |
|---|---|---|
| id | bigserial, PK | |
| transaction_id | uuid, FK transactions | |
| account_id | uuid, FK accounts | |
| direction | text | `debit` (money leaves) or `credit` (money enters) |
| amount_cents | bigint | check `> 0` |
| created_at | timestamptz | |

How the ledger works:

- A transfer of 10.00 writes two rows: a debit of 1000 on the sender and a credit of 1000 on the receiver.
- A deposit by an admin writes one row: a credit on the account.

This gives simple checks that money is never created or lost:

1. For every transfer: debits = credits.
2. For every account: `balance_cents` = its credits − its debits.
3. Across the whole database, per currency: the sum of all balances = the sum of all deposits.

**idempotency_keys**

| column | type | notes |
|---|---|---|
| user_id | uuid, FK users | |
| key | text | from the `Idempotency-Key` header, max 64 chars |
| request_hash | text | SHA-256 of the request body |
| transaction_id | uuid, FK transactions | |
| created_at | timestamptz | |

Primary key: `(user_id, key)`.

**webhooks**

| column | type | notes |
|---|---|---|
| id | uuid, PK | |
| user_id | uuid, FK users | |
| url | text | validated, max 2048 chars |
| created_at | timestamptz | |

The API only stores the URL. Sending real notifications is out of scope.

**audit_log**

| column | type | notes |
|---|---|---|
| id | bigserial, PK | |
| actor_user_id | uuid, FK users | |
| action | text | `account.deposit`, `account.freeze`, `account.unfreeze` |
| account_id | uuid, FK accounts | |
| details | jsonb | for example the amount |
| created_at | timestamptz | |

### 2.3 Error format

Every error, from every endpoint, looks like this:

```json
{
  "error": {
    "code": "INSUFFICIENT_FUNDS",
    "message": "The account balance is too low for this transfer.",
    "request_id": "6f1c..."
  }
}
```

| status | when | example codes |
|---|---|---|
| 400 | the request is malformed (wrong types, missing or unknown fields) | `VALIDATION_ERROR` |
| 401 | no token, bad token, expired token | `UNAUTHORIZED` |
| 403 | logged in, but the role is not allowed | `FORBIDDEN` |
| 404 | not found, **or** it belongs to another user | `NOT_FOUND` |
| 405 | the URL exists but not with this method (with an `Allow` header) | `METHOD_NOT_ALLOWED` |
| 409 | conflicts with existing data | `EMAIL_TAKEN`, `ACCOUNT_EXISTS`, `IDEMPOTENCY_KEY_REUSED` |
| 422 | valid request, but a business rule says no | `INSUFFICIENT_FUNDS`, `DAILY_LIMIT_EXCEEDED`, `ACCOUNT_FROZEN`, `SAME_ACCOUNT`, `CURRENCY_MISMATCH`, `INVALID_WEBHOOK_URL`, `WEBHOOK_LIMIT_REACHED` |
| 429 | too many login attempts (with a `Retry-After` header) | `RATE_LIMITED` |
| 500 | unexpected error; no stack trace or SQL in the body | `INTERNAL_ERROR` |
| 503 | `/health` only: the database does not answer | `SERVICE_UNAVAILABLE` |

Every response has an `X-Request-ID` header.

### 2.4 Endpoints (21)

Roles: **public** (no token), **customer**, **admin**, **owner** (the customer who owns the resource).

| method | path | who | main rules |
|---|---|---|---|
| GET | `/health` | public | returns `ok` if the database answers |
| POST | `/auth/register` | public | valid email, unique (case-insensitive); password 8-128 chars with a letter and a digit; always creates a `customer`; unknown fields (like `role`) are rejected |
| POST | `/auth/login` | public | returns an access token (15 min) and a refresh token (7 days); same error for wrong email and wrong password; max 5 attempts per minute per email |
| POST | `/auth/refresh` | public (refresh token in body) | returns a new access token; a revoked or expired refresh token gives 401 |
| POST | `/auth/logout` | customer, admin | revokes the given refresh token |
| GET | `/users/me` | customer, admin | own profile, never the password hash |
| POST | `/accounts` | customer | body: `currency`; one account per currency; starts at 0.00 |
| GET | `/accounts` | customer | only own accounts |
| GET | `/accounts/{id}` | owner, admin | other customers get 404 |
| GET | `/accounts/{id}/transactions` | owner, admin | history, see below |
| POST | `/transfers` | customer | see transfer rules below; returns 201 |
| GET | `/transfers` | customer | transfers where the user is sender or receiver, paginated |
| GET | `/transfers/{id}` | sender, receiver, admin | others get 404 |
| POST | `/webhooks` | customer | body: `url`; max 5 per user; URL rules below |
| GET | `/webhooks` | customer | own webhooks only |
| DELETE | `/webhooks/{id}` | owner | others get 404 |
| GET | `/admin/users` | admin | paginated, filter by email |
| POST | `/admin/accounts/{id}/deposit` | admin | body: `amount`; frozen accounts rejected; audited |
| POST | `/admin/accounts/{id}/freeze` | admin | audited |
| POST | `/admin/accounts/{id}/unfreeze` | admin | audited |
| GET | `/admin/audit-log` | admin | paginated, filter by action and account |

**Transfer rules** (checked in this order, in `routes/transfers.py`):

1. The `Idempotency-Key` header is required.
2. Admins cannot make transfers (403).
3. The request format (400 `VALIDATION_ERROR`): amount > 0, max 2 decimals, max 1,000,000.00; description max 140 characters. Checked before any business rule.
4. Same `Idempotency-Key` + same body from the same user: return the first result again, charge nothing. Same key + different body: 409 `IDEMPOTENCY_KEY_REUSED`. Checked before the business rules, so a retry never runs them again.
5. The caller must own `from_account_id`, and `to_account_id` must exist (404).
6. `from` and `to` must be different accounts (`SAME_ACCOUNT`).
7. Both accounts must have the same currency (`CURRENCY_MISMATCH`).
8. Neither account may be frozen.
9. No overdraft: the balance must cover the amount.
10. Daily limit: the total sent from one account in one UTC day may not go over 10,000.00 (in the account's currency).
11. Both accounts are locked (`SELECT ... FOR UPDATE`) during the transfer, so parallel transfers cannot overdraw.

**Transaction history** (`GET /accounts/{id}/transactions`):

- Pagination: `page` (1-10,000), `page_size` (1-100, default 20). The same limits apply to every list.
- Filters: `direction` (`in`, `out`), `from_date`, `to_date`, `min_amount`, `max_amount`.
- Sorting: `sort=created_at`, `-created_at` (default), `amount`, `-amount`. Any other value gives 400.
- Response: `{ "items": [...], "page": 1, "page_size": 20, "total": 57, "links": { "self": ..., "next": ..., "prev": ... } }`.

**Webhook URL rules** (any violation gives 422 `INVALID_WEBHOOK_URL` with a reason):

- scheme must be `https`
- max 2048 characters, no spaces
- no username or password in the URL (`https://user:pass@host`)
- port must be empty or 443
- host must not be `localhost` (any letter case, with or without a trailing dot) or a cloud metadata name (`metadata.google.internal`)
- host must not be a private, loopback, link-local (includes `169.254.169.254`) or unspecified IP, IPv4 or IPv6
- host must not be a number trick for an IP (`2130706433`, `0x7f000001`, `0177.0.0.1`)
- DNS is not looked up (a known limitation, written in DECISIONS.md)

---

## 3. Test strategy

### 3.1 Principles

- **Each test creates its own data** through the API (a new user, new accounts, deposits by the admin). No test depends on another test or on the order tests run in. This makes parallel runs safe.
- **Black box first.** API tests only use HTTP. The database is used for checks, plus one clearly named helper that moves a transaction's date back one day (to test the daily limit reset).
- **One helper for errors.** `assert_error(response, 422, "INSUFFICIENT_FUNDS")` checks the status, the code and the error format in one place.
- **Every response body is checked** against a pydantic model in `tests/framework/schemas`.
- **No padding.** A parametrized case counts only if it covers a different rule, boundary or attack.
- **Every test has a one-line docstring** saying what it checks. The STD is generated from these.
- **Markers:** `unit`, `api`, `db`, `authz`, `security`, `concurrency`, `contract`, `smoke`.

### 3.2 Suites

| # | Suite | What it proves | Rough count |
|---|---|---|---|
| 1 | Unit: money | Amount parsing rejects floats, 3 decimals, zero, negatives, too-large values; cents round-trip | 12 |
| 2 | Unit: webhook URL validator | Each SSRF trick is blocked (private IPs, IPv6, number tricks, credentials, ports, localhost forms) and normal public URLs pass | 45 |
| 3 | Unit: auth helpers | Password hashing and JWT create/verify, including expiry and wrong token type | 8 |
| 4 | Framework self-tests | The pagination link checker, factories and `assert_error` work, so a failing test means the API is wrong, not the framework | 15 |
| 5 | Auth API | Register validation (email, password rules, duplicates, case), login, refresh, logout | 40 |
| 6 | Authorization and data isolation | A role × endpoint matrix (public / customer / admin / owner), and every "user B reads or changes user A's data" case | 45 |
| 7 | Accounts | Create per currency, duplicates, invalid currency, listing only own accounts | 20 |
| 8 | Transfers | Every rule and its boundaries: exact balance, one cent over, zero, negative, 3 decimals, daily limit edge and reset, frozen sender or receiver, same account, currency mismatch, status 201 | 50 |
| 9 | Idempotency | Same key replays with no second charge, different body gives 409, keys are per user, missing key gives 400 | 10 |
| 10 | Transaction history | Pagination edges (empty, last page, past the end), each filter, combined filters, each sort, `total` is correct | 40 |
| 11 | Webhooks API | URL rules through the real endpoint, max 5 per user, list and delete only own | 20 |
| 12 | Admin and audit log | Deposits, freeze/unfreeze, every admin action writes exactly one audit row with the right actor | 18 |
| 13 | Database and ledger integrity | SQL checks after API calls: 2 balanced rows per transfer, balance = ledger sum, total balances = total deposits, failed transfers write nothing, replays write nothing, passwords and refresh tokens are hashed, DB constraints reject bad rows | 25 |
| 14 | Concurrency | Parallel transfers from one account never overdraw; parallel requests with one idempotency key charge once | 4 |
| 15 | Security | JWT tampering (alg=none, wrong key, edited role, expired, refresh token used as access token), SQL injection in filters and sort, mass assignment, login rate limit and `Retry-After`, no stack traces in errors, no user enumeration on login | 30 |
| 16 | Error format | Every error type has the same shape and a request id | 12 |
| 17 | Contract (Schemathesis) | Every operation in the OpenAPI spec: no 500s on generated input, responses match the documented schema | 21 |
| 18 | Response time | `POST /transfers` and history with 100 rows each answer in under 1 second | 2 |
| | **Total** | | **~417** |

### 3.3 The pagination link checker

`tests/framework/pagination_links.py` checks the `links.self/next/prev` links in paginated responses. It is a test helper, not part of the API, and has nothing to do with the webhook URL validator (which is API code that blocks unsafe URLs). For each link it checks:

- it is a well-formed URL on the API's own host
- the query parameters are right (`next` really is `page + 1`; filters and sort are kept)
- following it as the same user gives 200; following it as another user gives 404
- the last page has no `next`; the first page has no `prev`

It is used by the history and transfer list tests, and has its own self-tests.

---

## 4. Tools

| tool | why |
|---|---|
| Python 3.12 | one language for the API and the tests |
| FastAPI | small, and it generates the OpenAPI spec that Schemathesis needs |
| PostgreSQL 16 | real database with constraints and row locks |
| psycopg 3 | plain SQL from Python, used by the API and by the tests' SQL checks |
| PyJWT | small JWT library |
| bcrypt | password hashing |
| Docker Compose | starts the API and the database the same way locally and in CI |
| pytest | the test runner, with fixtures and parametrize |
| httpx | HTTP client for the service objects |
| pydantic | response schema checks in tests |
| Faker | readable random test data (names, emails) |
| pytest-xdist | runs tests in parallel |
| pytest-randomly | shuffles test order, so hidden dependencies between tests show up |
| pytest-cov | coverage report for the unit-tested API modules |
| Schemathesis | contract tests generated from the OpenAPI spec |
| allure-pytest | HTML report with steps and request/response attachments |
| ruff | lint and formatting, one tool |
| GitHub Actions | free CI with real PostgreSQL |

All are free and open source.

---

## 5. Buggy mode (planted bugs)

The point of a test suite is to catch bugs. To prove this one does, the API can run with realistic bugs switched on.

### 5.1 How it works

All switches are read in one small file, `api/app/bugs.py`:

```python
import os

# Planted bugs for testing the test suite. All are off unless switched on.
# BUGGY_MODE=1 turns on all bugs. PLANTED_BUGS=B01,B06 turns on only those.
_all_on = os.getenv("BUGGY_MODE") == "1"
_listed = os.getenv("PLANTED_BUGS", "").split(",")


def _on(bug_id):
    return _all_on or bug_id in _listed


B01_OVERDRAFT_OFF_BY_ONE = _on("B01")
B02_DAILY_LIMIT_IGNORES_CURRENT = _on("B02")
...
```

In the API code, each bug is a short `if` block with a comment, next to the correct code:

```python
# PLANTED BUG B01: overdraft check is off by one cent.
if bugs.B01_OVERDRAFT_OFF_BY_ONE:
    has_enough = balance + 1 >= amount
else:
    has_enough = balance >= amount
```

Rules:

- No env vars set means no bugs. The default always runs clean.
- No decorators, no monkeypatching, no other tricks. Only these `if` blocks.
- The tests never read `BUGGY_MODE` or `PLANTED_BUGS` and never skip anything because of them.
- The normal CI workflow never turns bugs on. The bug check has its own workflow, started by hand.

### 5.2 The planted bugs (15)

| id | area | bug | caught by |
|---|---|---|---|
| B01 | transfers | Overdraft check off by one: sending balance + 0.01 is accepted | transfers (one cent over), db (balance check) |
| B02 | transfers | Daily limit only checks what was already sent, not the new amount: the transfer that crosses the limit goes through | transfers (daily limit edge) |
| B03 | transfers | Transfer to the same account is allowed | transfers (same account) |
| B04 | transfers | Amount check is `< 0` instead of `<= 0`: a zero amount is accepted | transfers (zero amount), unit (money) |
| B05 | transfers | `POST /transfers` returns 200 instead of 201 | transfers (status code), contract |
| B06 | auth | Register does not check the email format (`not-an-email` is accepted) | auth (register validation) |
| B07 | auth | Register accepts a `role` field: anyone can sign up as admin | security (mass assignment) |
| B08 | auth | A refresh token still works after logout | auth (logout), security |
| B09 | auth | Expired access tokens are accepted | security (JWT) |
| B10 | authz | `GET /accounts/{id}` does not check the owner | authz (IDOR) |
| B11 | authz | `GET /accounts/{id}/transactions` does not check the owner | authz (IDOR) |
| B12 | idempotency | `Idempotency-Key` is ignored: a retried request charges twice | idempotency, db (row counts) |
| B13 | ledger | A transfer updates both balances but writes only the debit row to the ledger | db (ledger integrity) only |
| B14 | webhooks | The private range `172.16.0.0/12` is checked as `/16`, so `172.20.0.1` is accepted | unit (URL validator), webhooks API |
| B15 | history | Pagination offset is off by one: one item is skipped between page 1 and page 2 | history, pagination link checker |

B13 is on purpose a bug that no API response shows. Only the SQL checks find it.

`docs/PLANTED_BUGS.md` lists each bug with: what it is, the file it is in, and the exact test(s) that catch it.

### 5.3 How we prove every bug is caught

`scripts/check_planted_bugs.py`, for each bug:

1. Restarts the API with `PLANTED_BUGS=<id>`.
2. Runs the tests listed for that bug in `docs/PLANTED_BUGS.md`.
3. Marks the bug "caught" if at least one of them fails, "escaped" if all pass.

It prints a table: bug, tests, caught yes/no. The goal is 15/15 caught, with the full suite passing in normal mode.

The bugs are planted after the tests are written (phase 11). The bug list is already in this plan, so the tests are not written fully "blind", but they are written from the API rules, not from the bugs. If a bug escapes, that is a real gap: we add the missing test and say so in the STR.

---

## 6. QA documents (`docs/qa/`)

| document | content | when |
|---|---|---|
| **STP.md** (test plan) | scope and out of scope, test types, approach per area, environment, tools, entry and exit criteria, risks, test data, severity definitions, schedule | draft in phase 0 |
| **STD.md** (test design) | table of all test cases: id, suite, title, expected result, priority, automated test (file and name) | generated in phase 13 by `scripts/generate_std.py` from test names, markers and docstrings |
| **STR.md** (test results report) | what was run, pass/fail per suite, the 5-run stability results, coverage, planted bug results, real bugs found while building, known limitations, conclusion | phase 13, from real run output |
| **bugs/BUG-001.md ... BUG-015.md** | one JIRA-style report per planted bug: title, component, environment (`PLANTED_BUGS=Bxx`), severity, priority, steps to reproduce (real HTTP requests), expected, actual (real response from buggy mode), catching test | phase 12 |

Severity scale (defined in the STP): **Critical** (money lost or created, another user's data exposed, privilege escalation), **High** (business rule broken, security control weakened), **Medium** (wrong response, no money impact), **Low** (cosmetic, docs).

---

## 7. Quality checks

| check | when | pass rule |
|---|---|---|
| Full test suite | after every phase | all tests pass in normal mode |
| Lint (`ruff check`, `ruff format --check`) | after every phase and in CI | no findings |
| Coverage (pytest-cov) | from phase 10, in CI | report only, no gate |
| Stability run (`scripts/stability_run.sh`) | phase 13 | full suite 5 times in a row, random order, a new seed each run; all 5 pass |
| Planted bug check | from phase 11 | 15/15 caught |

**Coverage recommendation:** run pytest-cov on the API unit tests only, as a report with no gate. The black-box tests run against the API in another process, so measuring them needs extra setup, and a gate on a partial number would be misleading.

---

## 8. Review after each phase

Before showing a phase result, I review the work against the working rules in `docs/CONTRIBUTING.md` and fix problems first. The checklist:

1. Full test suite and lint pass, run fresh (not just the new tests).
2. Commits are small, one logical change each, with clear messages. Nothing pushed.
3. You could explain every new file in an interview. The API is still the simplest thing that works. No clever tricks, no abstraction used only once.
4. New design decisions are in DECISIONS.md.
5. Docs are plain language, no emoji walls, no marketing phrases.
6. No secrets in tracked files; only `.env.example`.
7. `tests/` does not import from `api/`, and no test reads `BUGGY_MODE` or `PLANTED_BUGS`.
8. Each new test has a docstring and checks something not already covered.

Then I stop and show: what was built in simple words, the test results, what the review found and fixed, and anything left open. I wait for your OK before the next phase.

---

## 9. Build phases

| # | Phase | What gets built | How we know it works |
|---|---|---|---|
| 0 | Repo setup | `git init`, docs (with `CONTRIBUTING.md`), STP draft, `.gitignore`, `.env.example`, `pyproject.toml`, `docker-compose.yml` with PostgreSQL only | `docker compose up` shows a healthy database; `ruff check` passes |
| 1 | Skeletons | API: `main.py`, `config.py`, `db.py`, `errors.py`, `/health`, request id, Dockerfile. Tests: `config.py`, `BaseClient`, conftest, a smoke test | the API starts in Docker; smoke test passes; an unknown URL returns the standard error format |
| 2 | Users and auth | users and refresh_tokens tables, register, login, refresh, logout, `/users/me`, admin user created at startup. Tests: `AuthClient`, user factory, schemas, `assert_error`, `DbHelper`, auth unit tests | auth suite passes; SQL check shows passwords are hashed |
| 3 | Accounts, deposits, freeze, audit log | accounts, transactions, ledger_entries, audit_log tables; admin endpoints. Tests: `AccountsClient`, `AdminClient`, funded-account factory | accounts and admin tests pass; ledger SQL checks pass after deposits |
| 4 | Transfers | transfer rules, ledger rows, row locking, `GET /transfers` | transfer suite, ledger checks after transfers, first concurrency test |
| 5 | Idempotency | idempotency_keys table and logic | idempotency suite, parallel same-key test |
| 6 | History + pagination links | pagination, filters, sorting, next/prev links | history suite, pagination link checker self-tests |
| 7 | Webhooks | `url_validator.py`, webhook endpoints | URL validator unit tests, webhooks API tests |
| 8 | Security and authz | login rate limit; `tokens.py`; role matrix and IDOR tests | security and authz suites pass |
| 9 | Contract + response time | Schemathesis setup, two response-time tests; fix any spec gaps found | contract suite passes with no 500s |
| 10 | Reports and CI | Allure; pytest-cov report; `ci.yml`: lint → unit → API/DB tests against real PostgreSQL → contract → reports as artifacts | local Allure report; workflow file is valid (a green CI run once you decide to push) |
| 11 | Planted bugs | `bugs.py`, the 15 bugs, `check_planted_bugs.py`, PLANTED_BUGS.md, `planted-bugs.yml` | normal mode: full suite passes; bug check: 15/15 caught |
| 12 | Bug reports | BUG-001 to BUG-015, with requests and responses from real buggy-mode runs | each report's steps reproduce the bug with `PLANTED_BUGS=Bxx` |
| 13 | Final pass | STD.md generated; 5-run stability run; STR.md; README; test count check (400+) | full suite green 5 times in a row; STR shows real numbers; a new reader can run everything from the README |

### What you should be able to explain after each phase

- **Phase 0:** What is in the repo, what Docker Compose starts, and why secrets live in `.env` and not in git.
- **Phase 1:** How a request reaches the API and how every error gets the same JSON shape; how the test framework's base client sends requests and logs them.
- **Phase 2:** How register and login work, what a JWT access token and a refresh token are, why passwords are hashed, and how the tests check that in the database.
- **Phase 3:** What a ledger row is, why a deposit writes one credit row, and how a test funds an account through the admin API before testing it.
- **Phase 4:** Every transfer rule and the boundary test for it, why a transfer writes a debit and a credit, and why two transfers at the same time cannot overdraw an account.
- **Phase 5:** What an idempotency key is, why payment APIs need one, and how the tests prove a retry does not charge twice.
- **Phase 6:** How pagination, filtering and sorting are tested, and what the pagination link checker checks in the next/prev links.
- **Phase 7:** What SSRF is, why a webhook URL like `https://169.254.169.254/` is dangerous, and how the validator and its tests block each trick.
- **Phase 8:** What IDOR is, how the role matrix tests work, and how forged JWTs (expired, wrong key, `alg=none`) are built and rejected.
- **Phase 9:** What contract testing is, what Schemathesis generates from the OpenAPI spec, and what it found.
- **Phase 10:** What each CI step does, how to read the Allure report, and what the coverage number does and does not mean.
- **Phase 11:** How buggy mode is switched on, how each bug works, and how the script proves each one is caught.
- **Phase 12:** How to write a clear bug report: steps, expected, actual, severity.
- **Phase 13:** What the STP, STD and STR are, how flaky tests are found, and the final numbers.
