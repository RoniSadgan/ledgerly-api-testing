# Ledgerly: payments API test automation

A portfolio project in two parts:

- **Ledgerly** (`api/`): a small payments REST API built with FastAPI and PostgreSQL.
- **Test framework** (`tests/`): a pytest framework that tests the API from the outside, over HTTP and with SQL checks in the database.

The project is being built in phases. See `docs/PLAN.md` for the full plan and `docs/DECISIONS.md` for design decisions.

## Status

Phase 12: bug reports. `docs/qa/bugs/` has one report for each planted bug, written like a
JIRA ticket: component, environment, severity and priority, steps with the real HTTP requests,
the expected response (from a run with no bugs) and the actual response (from a run with only
that bug on), the impact, and the test that catches it.

Phase 11: planted bugs. The API can run with 15 realistic bugs switched on, one at a time or
all together, to prove the tests catch them. `scripts/check_planted_bugs.py` turns on each bug
alone and runs the full suite: all 15 are caught. See "Planted bugs" below and
`docs/PLANTED_BUGS.md`.

Phase 10: reports, parallel runs and CI. Every request the tests send is a step in the Allure
report, with the request and the response attached (`tests/framework/http_client.py`). The
suite can run in 4 parallel workers with pytest-xdist (about 1.5 minutes instead of 5). The API
unit tests produce a coverage report. `.github/workflows/ci.yml` runs lint, the unit tests, the
API and database tests against a real PostgreSQL in Docker, and the contract tests, and keeps
both reports as downloads. The workflow file is checked locally with actionlint; it has not run
on GitHub yet.

Phase 9: contract tests and response time. `tests/contract/test_openapi_contract.py` uses
Schemathesis to read the API's OpenAPI spec (`/openapi.json`) and send generated requests to all
21 operations. Every response must be documented in the spec and match its schema, with no
500s, and invalid input must get a 4xx. A second test walks one real flow (login to logout) to
check the success answers. The first run showed that the spec did not list the API's error
responses; each route now lists them. It also found a real bug: a body that is not UTF-8 got the
error code `HTTP_ERROR` (see `docs/qa/BUGS_FOUND.md`, now fixed).
`tests/api/response_time` checks that a transfer and a history page of 100 rows each answer in
under 1 second.

Phase 8: security and permissions. Login is limited to 5 attempts per minute per email
(`api/app/rate_limit.py`); the 6th gets 429 with a `Retry-After` header. New tests:

- `tests/authz/test_role_matrix.py`: one table of every endpoint that needs a token; no token
  gives 401, the wrong role gives 403.
- `tests/security/test_jwt_tampering.py`: expired tokens, another key, `alg: none`, edited
  payloads, missing claims. The tokens are built by `tests/framework/tokens.py`.
- `tests/security/test_sql_injection.py`: SQL in filters, sort, search, login and saved text.
- `tests/security/test_login_rate_limit.py`, plus a test with 20 parallel login attempts.
- `tests/security/test_no_internal_errors.py`: odd input gets 400, never 500, and errors show
  no stack traces or SQL. Writing these found two real bugs (a huge page number and the NUL
  character both gave 500), now fixed; see `docs/qa/BUGS_FOUND.md`.

Phase 7: webhooks. A customer can save up to 5 webhook URLs (`POST`, `GET`, `DELETE /webhooks`).
Every URL is checked by `api/app/url_validator.py` against SSRF tricks: only `https` on port
443, no user info, no `localhost` or cloud metadata names, no private, loopback or link-local
IPs (IPv4 and IPv6), and no IPs written as decimal, hex or octal numbers. Unit tests cover each
trick; API tests check the rules through the real endpoint, the limit of 5 (also with parallel
requests) and that users cannot see or delete each other's webhooks.

Phase 6: transaction history and pagination links. `GET /accounts/{id}/transactions` lists an
account's deposits and transfers with paging, filters (direction, dates, amounts) and sorting.
It and `GET /transfers` return `next`/`prev`/`self` links. A link checker in the test framework
(`tests/framework/pagination_links.py`, with its own self-tests) checks every link the history
tests see: right host, right page, filters and sort kept, and only the owner can open them.

Phase 5 added idempotency: a transfer sent again with the same `Idempotency-Key` and the same
body returns the first transfer and charges nothing; the same key with a different body
returns 409.

Phase 4 added transfers: every transfer rule (overdraft, daily limit, frozen accounts, same
account, currency) has tests at its boundaries, SQL checks prove each transfer writes one
debit and one credit, and concurrency tests prove parallel transfers cannot overdraw an
account.

## Setting up Python

Requirements: Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt -r tests/requirements.txt
pip install -r api/requirements.txt   # only needed for the API unit tests (api/tests/unit)
ruff check .                  # lint
ruff format --check .         # formatting
```

## Running the API and the database

Requirements: Docker with Docker Compose.

```bash
cp .env.example .env          # then change the values if you want
docker compose up -d --build --wait   # builds the API, starts both, waits until healthy
docker compose ps             # both services should say "healthy"
curl http://localhost:8000/health     # {"status":"ok"}
docker compose down           # stop (add -v to also delete the data)
```

The tables are created from `api/schema.sql` the first time the database starts.
After `schema.sql` changes (for example after pulling a new phase), recreate the database:

```bash
docker compose down -v && docker compose up -d --build --wait
```

The API creates the admin user from `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env` when it starts.

The API's OpenAPI page is at http://localhost:8000/docs.

## Running the tests

Start the API first (see above), then:

```bash
pytest                        # all tests
pytest -m smoke               # only the quick "is it up" checks
pytest -m db                  # only the SQL checks
pytest -m concurrency         # only the parallel-request tests
pytest -m contract            # only the Schemathesis contract tests
pytest api/tests/unit         # only the API unit tests (no Docker needed)
```

To run the tests in parallel, use 4 workers:

```bash
pytest -n 4                   # about 1.5 minutes instead of about 5
```

Use at most 4. Each worker logs the admin in once, and the API allows 5 logins per minute for
one email. If you start a second run within a minute, the admin login gets `RATE_LIMITED`;
it then waits the `Retry-After` seconds (up to a minute) and tries once more.

The tests read the database password and the admin login from the same `.env` file.
They call the API at `http://localhost:8000`. To test another address, set `BASE_URL`,
for example `BASE_URL=http://localhost:9000 pytest`.

## Reports

**Allure report.** Each test shows the requests it sent as steps, with the request and the
response attached, so a failure can be read without running the test again.
Building the report needs Node.js 22 or newer.

```bash
pytest -n 4 --alluredir=allure-results
npx allure@3.34.1 awesome allure-results --single-file -o allure-report
open allure-report/index.html     # one file; opens in the browser without a server
```

Delete `allure-results` before a new run, or the old results are added to the new report.

**Coverage report.** Coverage is measured for the API unit tests only, on the five modules that
have unit tests (the list is in `pyproject.toml`). The API tests in `tests/` call the API in
Docker, in another process, so coverage cannot see what they run. The number is a report, not
a pass/fail rule.

```bash
pytest api/tests/unit --cov --cov-report=term-missing --cov-report=html
open htmlcov/index.html
```

## CI

`.github/workflows/ci.yml` runs on every push and pull request, in three jobs. Each job starts
only if the one before passed:

1. **lint**: `ruff check` and `ruff format --check`.
2. **unit-tests**: the API unit tests with coverage. The coverage report is kept as a download.
3. **api-tests**: copies `.env.example` to `.env`, starts the API and PostgreSQL with Docker
   Compose, runs the API and database tests with 4 workers, then the contract tests. It builds
   the Allure report even when tests fail, and keeps it as a download.

The reports are under "Artifacts" on the workflow run's page on GitHub. CI never switches on
the planted bugs.

## Planted bugs

The API has 15 planted bugs, all off unless switched on with `PLANTED_BUGS` or `BUGGY_MODE`.
`docs/PLANTED_BUGS.md` lists each bug and the tests that catch it.

```bash
PLANTED_BUGS=B01 docker compose up -d --wait api   # start the API with bug B01 on
docker compose up -d --wait api                    # back to no bugs
python scripts/check_planted_bugs.py               # check every bug is caught (about 25 minutes)
```

`.github/workflows/planted-bugs.yml` runs the check on GitHub, started by hand only.

Results of one run (December 2026), with only that bug on and the full suite run:

| bug | failed tests | bug | failed tests | bug | failed tests |
|---|---|---|---|---|---|
| B01 | 3 | B06 | 9 | B11 | 3 |
| B02 | 6 | B07 | 1 | B12 | 17 |
| B03 | 3 | B08 | 1 | B13 | 8 |
| B04 | 9 | B09 | 2 | B14 | 4 |
| B05 | 53 (31 failed, 22 errors) | B10 | 2 | B15 | 10 |

15 of 15 caught. B05 (200 instead of 201) breaks many tests because the test data factories
expect 201 from every transfer; the 22 errors are those factories failing in test setup.

Each bug has a bug report with the real requests and responses: `docs/qa/bugs/BUG-001.md` (B01)
to `BUG-015.md` (B15).
