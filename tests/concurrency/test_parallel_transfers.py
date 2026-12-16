"""Many transfers at the same moment, from threads. The API locks the account rows,
so the transfers run one after another and the rules still hold.

Without the lock, two transfers could both read a balance of 100.00, both pass the
overdraft check, and the account would send more than it had.
"""

from concurrent.futures import ThreadPoolExecutor

import pytest

pytestmark = pytest.mark.concurrency


def send_in_parallel(transfers_client, transfers):
    """Send all transfers at once. transfers: a list of (token, from_id, to_id, amount).

    Returns the status codes, in the same order.
    """
    with ThreadPoolExecutor(max_workers=len(transfers)) as pool:
        futures = [pool.submit(transfers_client.create, *transfer) for transfer in transfers]
        return [future.result().status_code for future in futures]


def test_parallel_transfers_never_overdraw(
    transfers_client, accounts_client, db, factory, user, other_user
):
    """10 transfers of 30.00 at once from 100.00: exactly 3 go through, the balance is 10.00."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)
    transfer = (user.access_token, sender["id"], receiver["id"], "30.00")

    statuses = send_in_parallel(transfers_client, [transfer] * 10)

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

    statuses = send_in_parallel(transfers_client, [a_to_b, b_to_a] * 10)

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

    statuses = send_in_parallel(transfers_client, [transfer] * 5)

    assert sorted(statuses) == [201] * 3 + [422] * 2
    assert accounts_client.balance(user.access_token, sender["id"]) == "11000.00"
