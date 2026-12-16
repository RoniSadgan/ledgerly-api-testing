"""The database's own rules (constraints) reject bad rows, even if the API had a bug.

Each test tries to write a bad row directly and expects PostgreSQL to refuse it.
"""

import psycopg
import pytest

pytestmark = pytest.mark.db


@pytest.mark.parametrize(
    "column, value",
    [("balance_cents", -1), ("status", "closed"), ("currency", "GBP")],
    ids=["negative-balance", "unknown-status", "unknown-currency"],
)
def test_accounts_table_rejects_bad_values(db, factory, user, column, value):
    """An account cannot have a negative balance, an unknown status or an unknown currency."""
    account = factory.account(user, "USD")

    with pytest.raises(psycopg.errors.CheckViolation):
        # The column name comes from the test's own list above, never from outside input.
        db.query_one(
            f"UPDATE accounts SET {column} = %s WHERE id = %s RETURNING id", (value, account["id"])
        )


def test_accounts_table_rejects_second_account_in_same_currency(db, factory, user):
    """The (user_id, currency) unique rule holds in the database too, not only in the API."""
    factory.account(user, "USD")

    with pytest.raises(psycopg.errors.UniqueViolation):
        db.query_one(
            "INSERT INTO accounts (user_id, currency) VALUES (%s, 'USD') RETURNING id", (user.id,)
        )


@pytest.mark.parametrize(
    "direction, amount_cents",
    [("credit", 0), ("credit", -100), ("sideways", 100)],
    ids=["zero-amount", "negative-amount", "unknown-direction"],
)
def test_ledger_rejects_bad_rows(admin_client, db, factory, admin, user, direction, amount_cents):
    """A ledger row must have an amount above 0 and a direction of debit or credit."""
    account = factory.account(user)
    transaction = admin_client.deposit(admin.access_token, account["id"], "1.00").json()

    with pytest.raises(psycopg.errors.CheckViolation):
        db.query_one(
            "INSERT INTO ledger_entries (transaction_id, account_id, direction, amount_cents) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (transaction["id"], account["id"], direction, amount_cents),
        )
