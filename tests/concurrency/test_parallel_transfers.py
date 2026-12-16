"""Many transfers at the same moment, from threads. The API locks the account rows,
so the transfers run one after another and the rules still hold.

Without the lock, two transfers could both read a balance of 100.00, both pass the
overdraft check, and the account would send more than it had.
"""

from concurrent.futures import ThreadPoolExecutor

import pytest

pytestmark = pytest.mark.concurrency


def send_in_parallel(transfers_client, transfers):
    """Send all transfers at once. transfers: a list of argument tuples for
    transfers_client.create: (token, from_id, to_id, amount), and optionally
    a description and an idempotency key after them.

    Returns the responses, in the same order.
    """
    with ThreadPoolExecutor(max_workers=len(transfers)) as pool:
        futures = [pool.submit(transfers_client.create, *transfer) for transfer in transfers]
        return [future.result() for future in futures]


def status_codes(responses):
    return [response.status_code for response in responses]


def test_parallel_transfers_never_overdraw(
    transfers_client, accounts_client, db, factory, user, other_user
):
    """10 transfers of 30.00 at once from 100.00: exactly 3 go through, the balance is 10.00."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)
    transfer = (user.access_token, sender["id"], receiver["id"], "30.00")

    statuses = status_codes(send_in_parallel(transfers_client, [transfer] * 10))

    assert sorted(statuses) == [201] * 3 + [422] * 7
    assert accounts_client.balance(user.access_token, sender["id"]) == "10.00"
    assert accounts_client.balance(other_user.access_token, receiver["id"]) == "90.00"
    assert db.accounts_where_balance_is_not_ledger_sum() == []


def test_parallel_transfers_in_both_directions_all_finish(
    transfers_client, accounts_client, factory, user, other_user
):
    """10 transfers A to B and 10 B to A at once all succeed: no deadlock, no 500."""
    a = factory.funded_account(user, "100.00")
    b = factory.funded_account(other_user, "100.00")
    a_to_b = (user.access_token, a["id"], b["id"], "1.00")
    b_to_a = (other_user.access_token, b["id"], a["id"], "1.00")

    statuses = status_codes(send_in_parallel(transfers_client, [a_to_b, b_to_a] * 10))

    assert statuses == [201] * 20
    assert accounts_client.balance(user.access_token, a["id"]) == "100.00"
    assert accounts_client.balance(other_user.access_token, b["id"]) == "100.00"


def test_parallel_transfers_respect_the_daily_limit(
    transfers_client, accounts_client, factory, user, other_user
):
    """5 transfers of 3,000.00 at once (enough money for all): only 3 fit in the 10,000.00 limit."""
    sender = factory.funded_account(user, "20000.00")
    receiver = factory.account(other_user)
    transfer = (user.access_token, sender["id"], receiver["id"], "3000.00")

    statuses = status_codes(send_in_parallel(transfers_client, [transfer] * 5))

    assert sorted(statuses) == [201] * 3 + [422] * 2
    assert accounts_client.balance(user.access_token, sender["id"]) == "11000.00"


# --- One Idempotency-Key, many requests at the same moment ---


def test_parallel_retries_with_one_key_charge_once(
    transfers_client, accounts_client, db, factory, user, other_user
):
    """10 identical requests with one key at once: all get 201 and the same transfer, one charge."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)
    retry = (user.access_token, sender["id"], receiver["id"], "10.00", None, "pay-1")

    responses = send_in_parallel(transfers_client, [retry] * 10)

    assert status_codes(responses) == [201] * 10
    assert len({response.json()["id"] for response in responses}) == 1
    assert accounts_client.balance(user.access_token, sender["id"]) == "90.00"
    assert len(db.get_idempotency_keys(user.id)) == 1


def test_parallel_different_amounts_with_one_key_make_one_transfer(
    transfers_client, db, factory, user, other_user
):
    """5 requests with one key and 5 different amounts at once: one 201, four 409."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)
    requests = [
        (user.access_token, sender["id"], receiver["id"], f"{amount}.00", None, "pay-1")
        for amount in range(1, 6)
    ]

    responses = send_in_parallel(transfers_client, requests)

    assert sorted(status_codes(responses)) == [201] + [409] * 4
    [winner] = [response.json() for response in responses if response.status_code == 201]
    winner_cents = db.get_transaction(winner["id"])["amount_cents"]
    assert db.get_account(sender["id"])["balance_cents"] == 10_000 - winner_cents


def test_parallel_requests_from_different_accounts_with_one_key_make_one_transfer(
    transfers_client, db, factory, user, other_user
):
    """One key sent at once from the user's USD, EUR and ILS accounts: one 201, two 409.

    These requests do not wait for the same account lock. If they run at the same
    moment, the database's (user_id, key) primary key stops the second transfer;
    if not, the later request finds the saved key. Either way: one transfer, no 500.
    """
    requests = []
    for currency in ["USD", "EUR", "ILS"]:
        sender = factory.funded_account(user, "100.00", currency=currency)
        receiver = factory.account(other_user, currency)
        requests.append((user.access_token, sender["id"], receiver["id"], "10.00", None, "pay-1"))

    responses = send_in_parallel(transfers_client, requests)

    assert sorted(status_codes(responses)) == [201, 409, 409]
    assert db.accounts_where_balance_is_not_ledger_sum() == []
    [saved_key] = db.get_idempotency_keys(user.id)
    [winner] = [response.json() for response in responses if response.status_code == 201]
    assert str(saved_key["transaction_id"]) == winner["id"]
