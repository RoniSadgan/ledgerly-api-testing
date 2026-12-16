# Ledgerly: payments API test automation

A portfolio project in two parts:

- **Ledgerly** (`api/`): a small payments REST API built with FastAPI and PostgreSQL.
- **Test framework** (`tests/`): a pytest framework that tests the API from the outside, over HTTP and with SQL checks in the database.

The project is being built in phases. See `docs/PLAN.md` for the full plan and `docs/DECISIONS.md` for design decisions.

## Status

Phase 0: repository setup. Only the database runs so far.

## Running the database

Requirements: Docker with Docker Compose.

```bash
cp .env.example .env          # then change the values if you want
docker compose up -d --wait   # starts PostgreSQL and waits until it is healthy
docker compose ps             # STATUS should say "healthy"
docker compose down           # stop (add -v to also delete the data)
```
