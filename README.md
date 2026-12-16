# Ledgerly: payments API test automation

A portfolio project in two parts:

- **Ledgerly** (`api/`): a small payments REST API built with FastAPI and PostgreSQL.
- **Test framework** (`tests/`): a pytest framework that tests the API from the outside, over HTTP and with SQL checks in the database.

The project is being built in phases. See `docs/PLAN.md` for the full plan and `docs/DECISIONS.md` for design decisions.

## Status

Phase 3: accounts and admin. On top of auth (phase 2), customers can open one account per
currency, and an admin can deposit money, freeze and unfreeze accounts, list users and read the
audit log. Every deposit writes a ledger row, and SQL checks prove that every balance equals its
ledger.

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
pytest api/tests/unit         # only the API unit tests (no Docker needed)
```

The tests read the database password and the admin login from the same `.env` file.
They call the API at `http://localhost:8000`. To test another address, set `BASE_URL`,
for example `BASE_URL=http://localhost:9000 pytest`.
