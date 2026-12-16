"""DbHelper: SQL queries that check what the API wrote to the database.

The tests read the database; they do not change data, except in methods whose name
starts with "force_", which exist to test time-based rules (such as token expiry)
without waiting days.
"""

import hashlib

import psycopg
from psycopg.rows import dict_row

from framework import config


class DbHelper:
    def __init__(self):
        # autocommit: every query runs on its own, so a failed query does not block the next one.
        self.conn = psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row)

    def query_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def query_all(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def get_user_by_email(self, email):
        return self.query_one("SELECT * FROM users WHERE email = %s", (email,))

    def get_refresh_tokens(self, user_id):
        return self.query_all("SELECT * FROM refresh_tokens WHERE user_id = %s", (user_id,))

    def get_refresh_token(self, refresh_token):
        """Find a refresh token's row by hashing the token, the same way the API stores it."""
        token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
        return self.query_one("SELECT * FROM refresh_tokens WHERE token_hash = %s", (token_hash,))

    def force_refresh_token_expired(self, refresh_token):
        """Move the token's expiry time into the past, to test that expired tokens fail."""
        token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
        self.conn.execute(
            "UPDATE refresh_tokens SET expires_at = now() - interval '1 second' "
            "WHERE token_hash = %s",
            (token_hash,),
        )

    def close(self):
        self.conn.close()
