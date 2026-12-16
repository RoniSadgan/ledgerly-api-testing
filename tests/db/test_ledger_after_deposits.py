"""SQL checks of what a deposit writes: one transaction, one credit ledger row, one audit row,
and a balance that always equals the ledger."""

import pytest

pytestmark = pytest.mark.db


def test_deposit_writes_one_transaction_row(admin_client, db, factory, admin, user):
    """A deposit writes one transactions row: type deposit, no sender, amount in cents."""
    account = factory.account(user, "ILS")

    admin_client.deposit(admin.access_token, account["id"], "10.50")

    rows = db.get_transactions(account["id"])
    assert len(rows) == 1
    assert rows[0]["type"] == "deposit"
    assert rows[0]["from_account_id"] is None
    assert rows[0]["amount_cents"] == 1050
    assert rows[0]["currency"] == "ILS"
    assert str(rows[0]["created_by"]) == admin.id


def test_deposit_writes_one_credit_ledger_row(admin_client, db, factory, admin, user):
    """A deposit writes exactly one ledger row: a credit of the amount, for that transaction."""
    account = factory.account(user)

    transaction = admin_client.deposit(admin.access_token, account["id"], "0.01").json()

    entries = db.get_ledger_entries(account["id"])
    assert len(entries) == 1
    assert entries[0]["direction"] == "credit"
    assert entries[0]["amount_cents"] == 1
    assert str(entries[0]["transaction_id"]) == transaction["id"]


def test_balance_equals_ledger_after_several_deposits(admin_client, db, factory, admin, user):
    """After three deposits, balance_cents equals the sum of the account's ledger rows."""
    account = factory.account(user)
    for amount in ["1.10", "2.20", "3.30"]:
        admin_client.deposit(admin.access_token, account["id"], amount)

    balance = db.get_account(account["id"])["balance_cents"]
    ledger_sum = sum(entry["amount_cents"] for entry in db.get_ledger_entries(account["id"]))
    assert balance == ledger_sum == 660


def test_rejected_deposit_writes_nothing(admin_client, db, factory, admin, user):
    """A deposit to a frozen account writes no transaction, ledger row or deposit audit row."""
    account = factory.account(user)
    admin_client.freeze(admin.access_token, account["id"])

    admin_client.deposit(admin.access_token, account["id"], "1.00")

    assert db.get_transactions(account["id"]) == []
    assert db.get_ledger_entries(account["id"]) == []
    assert [row["action"] for row in db.get_audit_rows(account["id"])] == ["account.freeze"]


def test_audit_row_is_written_with_the_admin_as_actor(admin_client, db, factory, admin, user):
    """The audit row for a deposit names the admin who made it."""
    account = factory.account(user)

    admin_client.deposit(admin.access_token, account["id"], "2.00")

    rows = db.get_audit_rows(account["id"])
    assert len(rows) == 1
    assert rows[0]["action"] == "account.deposit"
    assert str(rows[0]["actor_user_id"]) == admin.id


# --- Checks over the whole database ---
# These look at every account, so they also catch problems left by any earlier test.


def test_every_balance_equals_its_ledger(db, factory, user):
    """For every account in the database, balance_cents = credits - debits."""
    factory.funded_account(user, "9.99")  # make sure there is at least one funded account

    assert db.accounts_where_balance_is_not_ledger_sum() == []


def test_total_balances_equal_total_deposits_per_currency(db, factory, user):
    """For each currency, the sum of all balances equals the sum of all deposits."""
    factory.funded_account(user, "9.99", currency="EUR")

    assert db.currencies_where_balances_are_not_deposits() == []
