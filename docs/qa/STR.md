# Software Test Report (STR): Ledgerly API

Final results for the Ledgerly API and its test suite, from runs on 18 December 2026.
The plan is in `STP.md`, the test cases in `STD.md`.

## 1. Summary

| item | result |
|---|---|
| Test cases | 629 (331 test functions; 123 of the cases are API unit tests) |
| Full suite, normal mode | 629 passed, 0 failed |
| Stability: 5 full runs in a row, random order | 5 of 5 passed |
| Planted bugs caught | 15 of 15 |
| Real bugs found in our own code while building | 4, all fixed |
| Lint (`ruff check`, `ruff format --check`) | no findings |

All exit criteria in `STP.md` (section 5.2) are met. Testing is complete; the open risks are
the known limitations in section 8.

## 2. What was run

| item | value |
|---|---|
| Code | branch `main`, commit `ad6a1ea` (the API and test code are the same as in the runs) |
| API | Ledgerly in Docker (Python 3.12, FastAPI), started with `docker compose up` |
| Database | PostgreSQL 16.16 in Docker |
| Test runner | pytest 9.2 on the host (Python 3.12.16), 4 workers (`-n 4`), random order (pytest-randomly) |
| Machine | macOS 27.2, Docker 29.10, Docker Compose 5.8 |
| Mode | normal: no planted bugs switched on (except in the planted bug check, section 6) |

The full suite is every test in `tests/` and `api/tests/unit`: API tests over HTTP, SQL checks in
the database, authorization, security, concurrency, contract (Schemathesis) and response time
tests, the API unit tests, and the framework's self-tests. CI (`.github/workflows/ci.yml`) has
not run on GitHub yet, because the repository has not been pushed.

## 3. Results per suite

From the last stability run (section 4). The counts per suite come from `STD.md`.

| suite | priority | test cases | passed | failed |
|---|---|---|---|---|
| API: transfers | P1 | 73 | 73 | 0 |
| API: idempotency | P1 | 15 | 15 | 0 |
| authz | P1 | 44 | 44 | 0 |
| security | P1 | 58 | 58 | 0 |
| db | P1 | 45 | 45 | 0 |
| concurrency | P1 | 8 | 8 | 0 |
| API: health | P1 | 1 | 1 | 0 |
| API: auth | P2 | 61 | 61 | 0 |
| API: accounts | P2 | 19 | 19 | 0 |
| API: history | P2 | 68 | 68 | 0 |
| API: webhooks | P2 | 28 | 28 | 0 |
| API: admin | P2 | 43 | 43 | 0 |
| API: errors | P2 | 4 | 4 | 0 |
| contract | P2 | 3 | 3 | 0 |
| API: response_time | P3 | 2 | 2 | 0 |
| unit | P3 | 123 | 123 | 0 |
| framework_tests | P3 | 34 | 34 | 0 |
| **total** | | **629** | **629** | **0** |

The contract test `test_api_matches_its_openapi_spec` runs once per API operation, as 21
subtests; all 21 passed in every run.

## 4. Stability: 5 runs in a row

`scripts/stability_run.sh` ran the full suite 5 times in a row, each in a new random order
(a new pytest-randomly seed), with 4 workers. The database was not emptied between runs, so
each run worked on the data of all runs before it.

| run | seed | result | time |
|---|---|---|---|
| 1 | 13312 | 629 passed, 0 failed | 81.7 s |
| 2 | 20258 | 629 passed, 0 failed | 81.3 s |
| 3 | 31394 | 629 passed, 0 failed | 84.0 s |
| 4 | 14691 | 629 passed, 0 failed | 81.5 s |
| 5 | 405 | 629 passed, 0 failed | 81.8 s |

All 5 runs passed, with no failures, errors or reruns, so no test is flaky or depends
on the order of the tests or on an empty database. By the last run the database held the data
of all 5 runs.

## 5. Coverage

Coverage is measured for the API unit tests only, on the five modules that have unit tests
(see decision 64 in `DECISIONS.md`). It is a report, with no pass/fail limit.

| module | statements | missed | coverage |
|---|---|---|---|
| `api/app/auth.py` | 60 | 17 | 72% |
| `api/app/errors.py` | 47 | 12 | 74% |
| `api/app/money.py` | 19 | 1 | 95% |
| `api/app/rate_limit.py` | 18 | 1 | 94% |
| `api/app/url_validator.py` | 51 | 1 | 98% |
| **total** | **195** | **32** | **84%** |

The lines the unit tests miss in `auth.py` and `errors.py` are the parts that need a real
request or database (reading the user of a token, the error handlers). The API tests in
`tests/` run them, but coverage cannot see the API in Docker.

## 6. Planted bugs

`scripts/check_planted_bugs.py` started the API 15 times, each time with one planted bug on and
an empty database, and ran the full suite. A bug is caught if a test listed for it in
`PLANTED_BUGS.md` fails. **15 of 15 were caught.** No bug escaped, so no test had to be added.

| bug | report | severity | failed tests |
|---|---|---|---|
| B01 | BUG-001: one cent more than the balance returns 500 instead of 422 | High | 3 |
| B02 | BUG-002: the transfer that crosses the daily limit is accepted | High | 6 |
| B03 | BUG-003: a transfer to the same account is accepted | High | 3 |
| B04 | BUG-004: an amount of 0.00 returns 500 instead of 400 | Medium | 9 |
| B05 | BUG-005: a new transfer returns 200 instead of 201 | Medium | 53 (31 failed, 22 errors) |
| B06 | BUG-006: register accepts an email with no valid format | Medium | 9 |
| B07 | BUG-007: anyone can register as an admin | Critical | 1 |
| B08 | BUG-008: a refresh token still works after logout | High | 1 |
| B09 | BUG-009: expired access tokens are accepted | High | 2 |
| B10 | BUG-010: any customer can read another customer's account | Critical | 2 |
| B11 | BUG-011: any customer can read another customer's history | Critical | 3 |
| B12 | BUG-012: a retried transfer charges twice | Critical | 17 |
| B13 | BUG-013: a transfer writes no credit row to the ledger | Critical | 8 |
| B14 | BUG-014: a webhook URL with a private IP like 172.20.0.1 is accepted | High | 4 |
| B15 | BUG-015: history skips one item between page 1 and page 2 | Medium | 10 |

Notes:

- B03 was run again on its own on 18 December 2026. In the first run, another session restarted
  Docker during the run and 3 tests got connection errors. The new run: 3 failed, 626 passed,
  no errors.
- B05 fails many tests because the test data factories expect 201 from every transfer; the 22
  errors are those factories failing in test setup.
- B13 shows in no API response. Only the SQL checks in `tests/db` catch it.

## 7. Real bugs found while building

The tests found 4 bugs in the API code while it was being written. All are fixed, and each has
a test that keeps it fixed. Details in `BUGS_FOUND.md`.

| # | bug | found by |
|---|---|---|
| 1 | An amount written in full-width digits (`"１０"`) was accepted as 10.00 | unit test of `parse_amount` |
| 2 | A huge page number (`page=10**18`) on any list returned 500 | security test (odd input) |
| 3 | A NUL character in text fields (email, name, description, search) returned 500 | security test (odd input) |
| 4 | A request body that is not UTF-8 returned an unknown error code, `HTTP_ERROR` | Schemathesis contract test |

## 8. Known limitations

These are known and accepted; each is explained in `DECISIONS.md`.

- **Webhook URLs:** DNS is not looked up, so a host name that points to a private IP is
  accepted (decision 9). Some IPv6 forms that carry an IPv4 address are not checked
  (decision 49). Webhooks are stored, never called.
- **Login rate limit:** kept in memory, so it is lost on restart and works for one API process
  only. Anyone can lock a user out of login for a minute with 5 attempts (decision 53).
- **Coverage** is measured for the unit-tested modules only (decision 64).
- **Response time** is checked for two requests on a local machine, with a limit of 1 second.
  There is no load or performance test (decisions 17 and 61).
- **CI** has not run on GitHub yet; the workflow file was only checked locally with actionlint.
- **The planted bug check** was run once per bug. The tests were written before the bugs were
  planted, but the bug list was already in the plan.

## 9. Exit criteria (from `STP.md`)

| criterion | result |
|---|---|
| All tests pass in normal mode | met: 629 passed |
| The full suite passes 5 runs in a row in random order | met: 5 of 5 runs passed |
| All 15 planted bugs are caught | met: 15 of 15 |
| Each planted bug has a bug report | met: `bugs/BUG-001.md` to `BUG-015.md` |
| No open Critical or High bugs found during building | met: the 4 found are fixed |
| STR written with the final results | met: this document |

## 10. Conclusion

The suite covers every endpoint and every rule in the plan with 629 test cases, runs green in
random order and in parallel, and caught all 15 planted bugs, including one (B13) that only the
SQL checks can see. The main risks left are the limitations in section 8, mostly in the webhook
URL check and the login rate limit, which a production version would need to address.
