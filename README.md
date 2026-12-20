# Ledgerly: payments API test automation

[![CI](https://github.com/RoniSadgan/ledgerly-api-testing/actions/workflows/ci.yml/badge.svg)](https://github.com/RoniSadgan/ledgerly-api-testing/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.12-blue)
![tests](https://img.shields.io/badge/tests-629%20passing-brightgreen)
![planted bugs](https://img.shields.io/badge/planted%20bugs%20caught-15%2F15-brightgreen)

A QA portfolio project: a test automation framework in Python and pytest for **Ledgerly**, a
small payments REST API (FastAPI and PostgreSQL) built in this repo as the system under test.
The tests treat the API as a black box: they call it over HTTP and check the results in the
database with SQL. Users, accounts, deposits, transfers with idempotency, transaction history
with paging, webhooks and admin actions: 21 endpoints in all.

## How it fits together

```text
                 HTTP requests                    SQL
  pytest tests  ───────────────▶  Ledgerly API  ──────────▶  PostgreSQL
  (API clients,                   (FastAPI,                  (Docker)
   schemas,                        Docker)                       ▲
   factories)                                                    │
       │                                                         │
       └─────────────── SQL checks after each call ──────────────┘

  Schemathesis  ── generated requests from the OpenAPI spec ──▶  Ledgerly API
```

The tests never import the API's code. They talk to it the way a real client would, over HTTP,
and then read the database directly to check that the right rows were written.

## Key numbers

| | |
|---|---|
| Test cases | **629** (331 test functions), all passing |
| Planted bugs caught | **15 of 15**: the API can switch on 15 realistic bugs, one at a time, and the suite catches each one |
| Real bugs found | **4** in the API while building it (all fixed): [BUGS_FOUND.md](docs/qa/BUGS_FOUND.md) |
| Stability | **5 of 5** full runs passed in a row, each in a new random order, 4 in parallel |
| Run time | about 1.5 minutes for the full suite with 4 workers |

## Run it in 3 commands

You need Docker and Python 3.12 (in a virtual environment, see "Setting up Python" below).

```bash
cp .env.example .env && docker compose up -d --build --wait     # start the API and the database
pip install -r tests/requirements.txt -r api/requirements.txt   # install the test tools
pytest -n 4                                                      # run all 629 tests
```

## What is tested

| area | examples |
|---|---|
| Transfers and money | every transfer rule at its boundaries: exact balance, one cent over, zero, 3 decimals, the daily limit and its reset, frozen accounts, same account, currency mismatch |
| Idempotency | a retried transfer with the same `Idempotency-Key` charges once, also with parallel retries |
| Database and ledger (SQL) | every transfer writes one debit and one credit; each balance equals its ledger; failed transfers write nothing; passwords and tokens are stored hashed |
| Authorization | a role by endpoint matrix, and every "customer B reads or changes customer A's data" case |
| Security | JWT tampering (`alg: none`, wrong key, expired, edited role), SQL injection, mass assignment, login rate limit, no stack traces in errors, SSRF tricks in webhook URLs |
| Concurrency | parallel transfers never overdraw an account or go over the daily limit |
| History and paging | each filter and sort, and a link checker that follows every `next`/`prev` link |
| Contract | Schemathesis sends generated requests to all 21 operations; every answer must match the OpenAPI spec |
| Unit | money parsing, the webhook URL validator, password and JWT helpers |

Every test creates its own data, has a one-line docstring, and checks each response body
against a pydantic model. Every request is a step in the Allure report, with the request and
the response attached.

## Documents

| document | what it is |
|---|---|
| [docs/qa/STP.md](docs/qa/STP.md) | test plan: scope, approach, environment, exit criteria, risks |
| [docs/qa/STD.md](docs/qa/STD.md) | test design: every test case with its expected result and priority (generated from the tests) |
| [docs/qa/STR.md](docs/qa/STR.md) | test report: final results, stability runs, coverage, bugs, limitations |
| [docs/PLANTED_BUGS.md](docs/PLANTED_BUGS.md) | the 15 planted bugs and the tests that catch each one |
| [docs/qa/bugs/](docs/qa/bugs/) | a bug report for each planted bug, with the real requests and responses |
| [docs/qa/BUGS_FOUND.md](docs/qa/BUGS_FOUND.md) | the real bugs the tests found while building |
| [docs/DECISIONS.md](docs/DECISIONS.md) | design decisions: what we chose, why, and what we did not choose |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | working rules: commits, code style, tests, secrets, buggy mode |
| [docs/PLAN.md](docs/PLAN.md) | the full project plan and build phases |

## Project layout

```text
api/                 Ledgerly: the API (FastAPI, plain SQL), its tables (schema.sql) and unit tests
tests/framework/     the framework: HTTP client, one client class per resource, response
                     models, test data factories, SQL helper, error and pagination link checks
tests/api/           API tests, one folder per area (auth, transfers, history, ...)
tests/authz/         roles and data isolation between customers
tests/db/            SQL checks of the ledger and the stored data
tests/security/      attacks and security controls
tests/concurrency/   parallel requests
tests/contract/      Schemathesis tests from the OpenAPI spec
scripts/             planted bug check, STD generator, stability run
```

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

The tests run in a new random order every time (pytest-randomly). The seed is printed at the
top of the output (`Using --randomly-seed=...`); to run the same order again, pass it:
`pytest -n 4 --randomly-seed=12345`.

To check that no test is flaky or depends on another test, run the full suite 5 times in a
row, each in a new random order (about 8 minutes). The output of each run is saved in
`stability-results/`:

```bash
bash scripts/stability_run.sh
```

## Test design document (STD)

`docs/qa/STD.md` is generated from the tests: one row per test function, with its docstring as
the expected result. After adding or changing tests, build it again (no API needed):

```bash
python scripts/generate_std.py
```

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

![Allure report overview: 506 API and database tests, all passed](docs/images/allure-overview.jpg)

Each request is a step with its request and response attached. Here, a transfer of one cent
more than the balance is refused with 422 INSUFFICIENT_FUNDS:

![Allure test steps: the request and response of a refused transfer](docs/images/allure-test-steps.jpg)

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
