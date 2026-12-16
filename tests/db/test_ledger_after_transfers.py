"""SQL checks of what a transfer writes: one transaction row, one debit, one credit,
and balances that always equal the ledger. A refused transfer writes nothing."""

import pytest

pytestmark = pytest.mark.db


def test_transfer_writes_one_transaction_row(transfers_client, db, factory, user, other_user):
    """A transfer writes one transactions row: type transfer, both accounts, cents, the author."""
    sender = factory.funded_account(user, "100.00", currency="ILS")
    receiver = factory.account(other_user, "ILS")

    transfer = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "12.34", description="Books"
    ).json()

    row = db.get_transaction(transfer["id"])
    assert row["type"] == "transfer"
    assert str(row["from_account_id"]) == sender["id"]
    assert str(row["to_account_id"]) == receiver["id"]
    assert row["amount_cents"] == 1234
    assert row["currency"] == "ILS"
    assert row["description"] == "Books"
    assert str(row["created_by"]) == user.id


def test_transfer_writes_a_debit_and_a_credit(transfers_client, db, factory, user, other_user):
    """Exactly two ledger rows: a debit on the sender and a credit on the receiver, same amount."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)

    transfer = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "0.99"
    ).json()

    entries = db.get_ledger_entries_for_transaction(transfer["id"])
    rows = sorted((str(e["account_id"]), e["direction"], e["amount_cents"]) for e in entries)
    assert rows == sorted([(sender["id"], "debit", 99), (receiver["id"], "credit", 99)])


def test_balances_equal_the_ledger_after_transfers_both_ways(
    transfers_client, db, factory, user, other_user
):
    """After deposits and transfers in both directions, each balance = credits - debits."""
    a = factory.funded_account(user, "50.00")
    b = factory.funded_account(other_user, "20.00")
    transfers_client.create(user.access_token, a["id"], b["id"], "15.50")
    transfers_client.create(other_user.access_token, b["id"], a["id"], "5.25")

    for account, expected_cents in [(a, 3975), (b, 3025)]:
        entries = db.get_ledger_entries(account["id"])
        ledger = sum(
            e["amount_cents"] if e["direction"] == "credit" else -e["amount_cents"] for e in entries
        )
        assert db.get_account(account["id"])["balance_cents"] == ledger == expected_cents


@pytest.mark.parametrize(
    "problem", ["insufficient-funds", "frozen-receiver", "same-account", "currency-mismatch"]
)
def test_refused_transfer_writes_nothing(
    transfers_client, admin_client, db, factory, admin, user, other_user, problem
):
    """A refused transfer leaves no transaction, no ledger row and no balance change."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user, "EUR" if problem == "currency-mismatch" else "USD")
    if problem == "frozen-receiver":
        admin_client.freeze(admin.access_token, receiver["id"])
    to_id = sender["id"] if problem == "same-account" else receiver["id"]
    amount = "10.01" if problem == "insufficient-funds" else "1.00"

    response = transfers_client.create(user.access_token, sender["id"], to_id, amount)

    assert response.status_code == 422
    assert len(db.get_transactions(sender["id"])) == 1  # only the deposit
    assert len(db.get_ledger_entries(sender["id"])) == 1
    assert db.get_transactions(receiver["id"]) == []
    assert db.get_account(sender["id"])["balance_cents"] == 1000
    assert db.get_account(receiver["id"])["balance_cents"] == 0


# --- Checks over the whole database ---


def test_every_transfer_has_a_matching_debit_and_credit(
    transfers_client, db, factory, user, other_user
):
    """For every transfer in the database: two ledger rows, debit = credit = the amount."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    transfers_client.create(user.access_token, sender["id"], receiver["id"], "3.00")

    assert db.transfers_where_debits_are_not_credits() == []


def test_transfers_do_not_create_or_lose_money(transfers_client, db, factory, user, other_user):
    """After transfers, every balance still equals its ledger, and per currency the sum
    of all balances still equals the sum of all deposits."""
    sender = factory.funded_account(user, "10.00", currency="EUR")
    receiver = factory.account(other_user, "EUR")
    transfers_client.create(user.access_token, sender["id"], receiver["id"], "7.77")

    assert db.accounts_where_balance_is_not_ledger_sum() == []
    assert db.currencies_where_balances_are_not_deposits() == []
