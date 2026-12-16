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
