# Ledgerly: payments API test automation

A portfolio project in two parts:

- **Ledgerly** (`api/`): a small payments REST API built with FastAPI and PostgreSQL.
- **Test framework** (`tests/`): a pytest framework that tests the API from the outside, over HTTP and with SQL checks in the database.

The project is being built in phases. See `docs/PLAN.md` for the full plan and `docs/DECISIONS.md` for design decisions.

## Status

Phase 1: skeletons. The API runs in Docker with only `GET /health`, and the test framework has its first tests.

## Setting up Python

Requirements: Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt -r tests/requirements.txt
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

The API's OpenAPI page is at http://localhost:8000/docs.

## Running the tests

Start the API first (see above), then:

```bash
pytest                        # all tests
pytest -m smoke               # only the quick "is it up" checks
```

The tests call the API at `http://localhost:8000`. To test another address, set `BASE_URL`,
for example `BASE_URL=http://localhost:9000 pytest`.
