-- All Ledgerly tables, in plain SQL.
-- PostgreSQL runs this file once, the first time the database starts with an empty volume
-- (docker-compose.yml mounts it into /docker-entrypoint-initdb.d).
-- After changing this file, recreate the database: docker compose down -v

CREATE TABLE users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email         text NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash text NOT NULL,
    full_name     text NOT NULL,
    role          text NOT NULL CHECK (role IN ('customer', 'admin')),
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- Only the SHA-256 hash of a refresh token is stored, never the token itself.
CREATE TABLE refresh_tokens (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid NOT NULL REFERENCES users (id),
    token_hash text NOT NULL UNIQUE,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz
);

-- One account per user and currency. Money is stored in cents: 10.50 is 1050.
CREATE TABLE accounts (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       uuid NOT NULL REFERENCES users (id),
    currency      text NOT NULL CHECK (currency IN ('USD', 'EUR', 'ILS')),
    balance_cents bigint NOT NULL DEFAULT 0 CHECK (balance_cents >= 0),
    status        text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen')),
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, currency)
);

-- One row per deposit or transfer. A deposit has no from_account_id.
CREATE TABLE transactions (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    type            text NOT NULL CHECK (type IN ('deposit', 'transfer')),
    from_account_id uuid REFERENCES accounts (id),
    to_account_id   uuid NOT NULL REFERENCES accounts (id),
    amount_cents    bigint NOT NULL CHECK (amount_cents > 0),
    currency        text NOT NULL CHECK (currency IN ('USD', 'EUR', 'ILS')),
    description     text CHECK (length(description) <= 140),
    created_by      uuid NOT NULL REFERENCES users (id),
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX transactions_created_at_idx ON transactions (created_at);

-- Every change to a balance, written once and never changed.
-- debit: money leaves the account. credit: money enters the account.
CREATE TABLE ledger_entries (
    id             bigserial PRIMARY KEY,
    transaction_id uuid NOT NULL REFERENCES transactions (id),
    account_id     uuid NOT NULL REFERENCES accounts (id),
    direction      text NOT NULL CHECK (direction IN ('debit', 'credit')),
    amount_cents   bigint NOT NULL CHECK (amount_cents > 0),
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- What admins did, and to which account.
CREATE TABLE audit_log (
    id            bigserial PRIMARY KEY,
    actor_user_id uuid NOT NULL REFERENCES users (id),
    action        text NOT NULL
                  CHECK (action IN ('account.deposit', 'account.freeze', 'account.unfreeze')),
    account_id    uuid NOT NULL REFERENCES accounts (id),
    details       jsonb NOT NULL DEFAULT '{}',
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- The Idempotency-Key a customer sent with a transfer that went through.
-- A retry with the same key and the same body gets this transfer back, instead of a second one.
-- request_hash: SHA-256 of the request body, to notice the same key with a different body.
CREATE TABLE idempotency_keys (
    user_id        uuid NOT NULL REFERENCES users (id),
    key            text NOT NULL CHECK (length(key) BETWEEN 1 AND 64),
    request_hash   text NOT NULL,
    transaction_id uuid NOT NULL UNIQUE REFERENCES transactions (id),
    created_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, key)
);

-- Webhook URLs a customer wants to be told about. The API only stores them; it never calls them.
-- The API checks each URL first (app/url_validator.py) and allows at most 5 per user.
CREATE TABLE webhooks (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid NOT NULL REFERENCES users (id),
    url        text NOT NULL CHECK (length(url) BETWEEN 1 AND 2048),
    created_at timestamptz NOT NULL DEFAULT now()
);
