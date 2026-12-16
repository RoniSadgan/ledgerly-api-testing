"""SQL checks of the idempotency_keys table: a transfer saves its key, a retry writes
nothing new, and a refused request saves no key."""

import psycopg
import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.db


def test_transfer_saves_its_key(transfers_client, db, factory, user, other_user):
    """One idempotency_keys row: the user, the key, the transfer, and a SHA-256 hash (64 hex)."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    transfer = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", idempotency_key="pay-1"
    ).json()

    [row] = db.get_idempotency_keys(user.id)
    assert row["key"] == "pay-1"
    assert str(row["transaction_id"]) == transfer["id"]
    assert len(row["request_hash"]) == 64
    assert all(char in "0123456789abcdef" for char in row["request_hash"])


def test_retries_write_nothing_new(transfers_client, db, factory, user, other_user):
    """Three requests with one key: one transaction row, one debit, one key row."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    for _ in range(3):
        transfers_client.create(
            user.access_token, sender["id"], receiver["id"], "1.00", idempotency_key="pay-1"
        )

    transfers = [t for t in db.get_transactions(sender["id"]) if t["type"] == "transfer"]
    debits = [e for e in db.get_ledger_entries(sender["id"]) if e["direction"] == "debit"]
    assert len(transfers) == 1
    assert len(debits) == 1
    assert len(db.get_idempotency_keys(user.id)) == 1
    assert db.get_account(sender["id"])["balance_cents"] == 900


@pytest.mark.parametrize("problem", ["insufficient-funds", "key-reused"])
def test_refused_request_saves_no_key(transfers_client, db, factory, user, other_user, problem):
    """A refused transfer (422) and a reused key (409) write no key row and no transfer."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    if problem == "key-reused":
        transfers_client.create(
            user.access_token, sender["id"], receiver["id"], "1.00", idempotency_key="pay-1"
        )
        keys_before, expected_status, expected_code = 1, 409, "IDEMPOTENCY_KEY_REUSED"
    else:
        keys_before, expected_status, expected_code = 0, 422, "INSUFFICIENT_FUNDS"
    transactions_before = len(db.get_transactions(sender["id"]))

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "50.00", idempotency_key="pay-1"
    )

    assert_error(response, expected_status, expected_code)
    assert len(db.get_idempotency_keys(user.id)) == keys_before
    assert len(db.get_transactions(sender["id"])) == transactions_before


def test_table_rejects_the_same_key_twice_for_one_user(
    transfers_client, admin_client, db, factory, admin, user, other_user
):
    """The (user_id, key) primary key holds in the database too, not only in the API."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", idempotency_key="pay-1"
    )
    # A transaction id that no key row uses yet, so only the primary key can refuse the row.
    deposit = admin_client.deposit(admin.access_token, sender["id"], "1.00").json()

    with pytest.raises(psycopg.errors.UniqueViolation):
        db.query_one(
            "INSERT INTO idempotency_keys (user_id, key, request_hash, transaction_id) "
            "VALUES (%s, 'pay-1', 'hash', %s) RETURNING key",
            (user.id, deposit["id"]),
        )
