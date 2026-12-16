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

    def get_account(self, account_id):
        return self.query_one("SELECT * FROM accounts WHERE id = %s", (account_id,))

    def get_transactions(self, account_id):
        """Transactions where the account is the sender or the receiver, oldest first."""
        return self.query_all(
            "SELECT * FROM transactions WHERE %s IN (from_account_id, to_account_id) "
            "ORDER BY created_at",
            (account_id,),
        )

    def get_ledger_entries(self, account_id):
        return self.query_all(
            "SELECT * FROM ledger_entries WHERE account_id = %s ORDER BY id", (account_id,)
        )

    def get_transaction(self, transaction_id):
        return self.query_one("SELECT * FROM transactions WHERE id = %s", (transaction_id,))

    def get_ledger_entries_for_transaction(self, transaction_id):
        return self.query_all(
            "SELECT * FROM ledger_entries WHERE transaction_id = %s ORDER BY id",
            (transaction_id,),
        )

    def force_transaction_to_yesterday(self, transaction_id):
        """Move a transaction (and its ledger rows) back one day, to test the daily limit reset."""
        self.conn.execute(
            "UPDATE transactions SET created_at = created_at - interval '1 day' WHERE id = %s",
            (transaction_id,),
        )
        self.conn.execute(
            "UPDATE ledger_entries SET created_at = created_at - interval '1 day' "
            "WHERE transaction_id = %s",
            (transaction_id,),
        )

    def get_idempotency_keys(self, user_id):
        """The Idempotency-Keys saved for a user, oldest first."""
        return self.query_all(
            "SELECT * FROM idempotency_keys WHERE user_id = %s ORDER BY created_at", (user_id,)
        )

    def get_webhooks(self, user_id):
        """The webhooks saved for a user, oldest first."""
        return self.query_all(
            "SELECT * FROM webhooks WHERE user_id = %s ORDER BY created_at, id", (user_id,)
        )

    def get_audit_rows(self, account_id):
        return self.query_all(
            "SELECT * FROM audit_log WHERE account_id = %s ORDER BY id", (account_id,)
        )

    # --- Ledger checks over the whole database. Each returns the rows that break a rule,
    # --- so an empty list means "all good". One SQL statement each, so they see one moment.

    def accounts_where_balance_is_not_ledger_sum(self):
        """Accounts whose balance_cents is not (their credits - their debits)."""
        return self.query_all(
            """
            SELECT id, balance_cents, ledger_cents
            FROM (
                SELECT a.id, a.balance_cents,
                       coalesce(sum(CASE WHEN l.direction = 'credit' THEN l.amount_cents
                                         ELSE -l.amount_cents END), 0) AS ledger_cents
                FROM accounts a
                LEFT JOIN ledger_entries l ON l.account_id = a.id
                GROUP BY a.id
            ) per_account
            WHERE balance_cents <> ledger_cents
            """
        )

    def currencies_where_balances_are_not_deposits(self):
        """Currencies where the sum of all balances is not the sum of all deposits.

        Transfers only move money between accounts, so only deposits add money.
        """
        return self.query_all(
            """
            SELECT b.currency, b.balances, coalesce(d.deposits, 0) AS deposits
            FROM (SELECT currency, sum(balance_cents) AS balances
                  FROM accounts GROUP BY currency) b
            LEFT JOIN (SELECT currency, sum(amount_cents) AS deposits
                       FROM transactions WHERE type = 'deposit' GROUP BY currency) d
                   ON d.currency = b.currency
            WHERE b.balances <> coalesce(d.deposits, 0)
            """
        )

    def transfers_where_debits_are_not_credits(self):
        """Transfers without exactly two ledger rows: a debit and a credit of the amount."""
        return self.query_all(
            """
            SELECT id, amount_cents, ledger_rows, debits, credits
            FROM (
                SELECT t.id, t.amount_cents, count(l.id) AS ledger_rows,
                       coalesce(sum(l.amount_cents) FILTER (WHERE l.direction = 'debit'), 0)
                           AS debits,
                       coalesce(sum(l.amount_cents) FILTER (WHERE l.direction = 'credit'), 0)
                           AS credits
                FROM transactions t
                LEFT JOIN ledger_entries l ON l.transaction_id = t.id
                WHERE t.type = 'transfer'
                GROUP BY t.id
            ) per_transfer
            WHERE ledger_rows <> 2 OR debits <> amount_cents OR credits <> amount_cents
            """
        )

    def close(self):
        self.conn.close()
