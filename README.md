# Ledgerly: payments API test automation

A portfolio project in two parts:

- **Ledgerly** (`api/`): a small payments REST API built with FastAPI and PostgreSQL.
- **Test framework** (`tests/`): a pytest framework that tests the API from the outside, over HTTP and with SQL checks in the database.

The project is being built in phases. See `docs/PLAN.md` for the full plan and `docs/DECISIONS.md` for design decisions.

## Status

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

The tests read the database password and the admin login from the same `.env` file.
They call the API at `http://localhost:8000`. To test another address, set `BASE_URL`,
for example `BASE_URL=http://localhost:9000 pytest`.
