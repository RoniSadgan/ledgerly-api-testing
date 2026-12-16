# Software Test Plan (STP): Ledgerly API

| | |
|---|---|
| Product | Ledgerly payments REST API |
| Document status | Draft (phase 0). Updated if the scope changes. |
| Related documents | `docs/PLAN.md` (requirements and design), `docs/qa/STD.md` (test cases), `docs/qa/STR.md` (results) |

## 1. Purpose

This plan describes what will be tested in the Ledgerly API, how, with which tools, and when testing is considered done.

## 2. Scope

### 2.1 In scope

| area | what is tested |
|---|---|
| Authentication | register, login, refresh, logout, token handling, password rules |
| Authorization | which role can call which endpoint; one user cannot read or change another user's data |
| Accounts | create per currency, list, view, freeze and unfreeze |
| Deposits | admin deposits and their audit log entries |
| Transfers | every business rule and its boundaries: overdraft, daily limit, frozen accounts, same account, currency mismatch, amount format |
| Idempotency | a retried transfer with the same key never charges twice |
| Transaction history | pagination, filtering, sorting, and the next/prev links |
| Webhooks | URL validation against SSRF, per-user limits, ownership |
| Data integrity | SQL checks after API calls: ledger rows, balances, hashed secrets, database constraints |
| Concurrency | parallel transfers and parallel retries on the same account |
| Security | JWT tampering, SQL injection, mass assignment, rate limiting, error leaks, user enumeration |
| API contract | responses match the OpenAPI spec; no server errors on generated input |
| Error format | every error has the same JSON shape and a request id |
| Response time | two basic checks (transfer, history page) under 1 second |

### 2.2 Out of scope

- UI or browser testing (there is no UI).
- Load and stress testing.
- Currency conversion and refunds (not part of the product).
- Sending webhook notifications (the API only stores the URL).
- DNS-based SSRF (a hostname that resolves to a private IP). Known limitation, see `docs/DECISIONS.md`.
- Infrastructure security (Docker, network, TLS).

## 3. Test approach

### 3.1 Test levels and types

| level / type | how | tool |
|---|---|---|
| Unit | pure functions in the API: money parsing, URL validator, password and JWT helpers | pytest |
| API (black box) | HTTP requests through service objects; response bodies checked against pydantic models | pytest, httpx, pydantic |
| Database | SQL queries after API calls, to check what was really stored | pytest, psycopg |
| Authorization | a role × endpoint matrix plus cross-user (IDOR) cases | pytest parametrize |
| Security | negative tests with forged tokens and malicious input | pytest, PyJWT |
| Concurrency | parallel requests from threads against one account | pytest, threads |
| Contract | tests generated from the OpenAPI spec | Schemathesis |

### 3.2 Test design techniques

- **Boundary value analysis:** amounts (0, 0.01, balance, balance + 0.01, daily limit), string lengths, page sizes.
- **Equivalence partitioning:** valid and invalid groups for emails, passwords, currencies, URLs.
- **Decision tables:** role × endpoint × ownership for authorization.
- **Error guessing:** known attack patterns (SSRF tricks, JWT `alg=none`, SQL injection strings).
- **State-based:** account states (active, frozen) and token states (valid, expired, revoked).

### 3.3 Test data

- Every test creates its own users and accounts through the API, using factories with random but readable data (Faker).
- Accounts are funded through the admin deposit endpoint.
- No shared data between tests, so tests can run in parallel and in random order.
- The only direct database change is a clearly named helper that moves a transaction's date back one day (to test the daily limit reset).

### 3.4 Checking the test suite itself (planted bugs)

The API has a buggy mode with 15 realistic planted bugs (see `docs/PLANTED_BUGS.md`, from phase 11). A script turns them on one at a time and checks that at least one test fails for each. An escaped bug is treated as a gap in the test suite.

## 4. Test environment

| item | value |
|---|---|
| API | Ledgerly in a Docker container (Python 3.12, FastAPI) |
| Database | PostgreSQL 16 in a Docker container |
| Test runner | pytest on the host or the CI runner |
| CI | GitHub Actions, real PostgreSQL |
| Configuration | `.env` file (template: `.env.example`) |

## 5. Entry and exit criteria

### 5.1 Entry criteria (to start testing a phase)

- The phase's endpoints are built and the API starts in Docker.
- The database starts healthy.
- The previous phase's tests all pass.

### 5.2 Exit criteria (testing is done)

- All tests pass in normal mode.
- The full suite passes 5 runs in a row in random order (no flaky tests).
- All 15 planted bugs are caught.
- Each planted bug has a bug report.
- No open Critical or High bugs found during building.
- STR written with the final results.

## 6. Defect severity

| severity | meaning | example |
|---|---|---|
| Critical | money is lost or created, another user's data is exposed, or privilege escalation | a retried transfer charges twice |
| High | a business rule is broken or a security control is weakened | a transfer goes over the daily limit |
| Medium | a wrong response with no money or security impact | wrong status code on success |
| Low | cosmetic or documentation issue | a typo in an error message |

Priority (P1 to P4) is set per bug report, based on severity and how likely the bug is to happen.

## 7. Risks

| risk | effect | what we do |
|---|---|---|
| Tests depend on each other | false passes or random failures | every test creates its own data; random order runs |
| Flaky timing in concurrency and response-time tests | random failures | generous limits; 5-run stability check |
| Tests share code with the API | a bug in shared code hides itself | tests never import API code |
| Tests written to match known bugs | suite looks better than it is | tests written from the rules first, bugs planted later |
| The OpenAPI spec is wrong | contract tests pass on wrong behavior | API tests use their own response models, not the spec |

## 8. Deliverables

- Automated test suite (`tests/`, `api/tests/unit/`)
- STD: test case table (`docs/qa/STD.md`), generated from the tests
- Bug reports for planted bugs (`docs/qa/bugs/`)
- STR: test results report (`docs/qa/STR.md`)
- Allure report and coverage report (CI artifacts)

## 9. Schedule

Testing follows the build phases in `docs/PLAN.md`, section 9. Each phase ends with a full test run and a review before the next phase starts.
