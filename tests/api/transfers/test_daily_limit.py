"""The daily limit: one account may send at most 10,000.00 per UTC day.

Deposits and money received do not count; only transfers sent from that account.
"""

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.api


def test_sending_exactly_the_limit_in_one_transfer_is_allowed(
    transfers_client, factory, user, other_user
):
    """Boundary: one transfer of exactly 10,000.00 is allowed."""
    sender = factory.funded_account(user, "20000.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "10000.00")

    assert response.status_code == 201


def test_one_cent_over_the_limit_in_one_transfer_is_refused(
    transfers_client, accounts_client, factory, user, other_user
):
    """Boundary: one transfer of 10,000.01 returns 422 DAILY_LIMIT_EXCEEDED, nothing moves."""
    sender = factory.funded_account(user, "20000.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "10000.01")

    assert_error(response, 422, "DAILY_LIMIT_EXCEEDED")
    assert accounts_client.balance(user.access_token, sender["id"]) == "20000.00"


def test_transfers_add_up_to_the_limit_and_then_stop(transfers_client, factory, user, other_user):
    """6,000.00 + 4,000.00 reach the limit exactly; one more cent is refused."""
    sender = factory.funded_account(user, "20000.00")
    receiver = factory.account(other_user)

    first = transfers_client.create(user.access_token, sender["id"], receiver["id"], "6000.00")
    second = transfers_client.create(user.access_token, sender["id"], receiver["id"], "4000.00")
    third = transfers_client.create(user.access_token, sender["id"], receiver["id"], "0.01")

    assert first.status_code == 201
    assert second.status_code == 201
    assert_error(third, 422, "DAILY_LIMIT_EXCEEDED")


def test_the_transfer_that_would_cross_the_limit_is_refused(
    transfers_client, factory, user, other_user
):
    """After 6,000.00 sent, a transfer of 4,000.01 is refused: the new amount counts too."""
    sender = factory.funded_account(user, "20000.00")
    receiver = factory.account(other_user)
    transfers_client.create(user.access_token, sender["id"], receiver["id"], "6000.00")

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "4000.01")

    assert_error(response, 422, "DAILY_LIMIT_EXCEEDED")


def test_largest_amount_is_valid_but_over_the_daily_limit(
    transfers_client, factory, user, other_user
):
    """1,000,000.00 is a valid amount (no 400), but always over the daily limit (422)."""
    sender = factory.funded_account(user, "1000000.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1000000.00"
    )

    assert_error(response, 422, "DAILY_LIMIT_EXCEEDED")


def test_refused_transfers_do_not_count_toward_the_limit(
    transfers_client, factory, user, other_user
):
    """A refused 10,000.01 does not use up the limit: 10,000.00 still works after it."""
    sender = factory.funded_account(user, "20000.00")
    receiver = factory.account(other_user)
    transfers_client.create(user.access_token, sender["id"], receiver["id"], "10000.01")

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "10000.00")

    assert response.status_code == 201


def test_money_received_does_not_count_toward_the_limit(
    transfers_client, factory, user, other_user
):
    """An account that received 10,000.00 today can still send 10,000.00 today."""
    account = factory.account(user)
    payer = factory.funded_account(other_user, "10000.00")
    third = factory.account(factory.user())
    transfers_client.create(other_user.access_token, payer["id"], account["id"], "10000.00")

    response = transfers_client.create(user.access_token, account["id"], third["id"], "10000.00")

    assert response.status_code == 201


def test_the_limit_is_per_account(transfers_client, factory, user, other_user):
    """A customer whose USD account reached the limit can still send from their EUR account."""
    usd = factory.funded_account(user, "10000.00", currency="USD")
    eur = factory.funded_account(user, "10000.00", currency="EUR")
    usd_receiver = factory.account(other_user, "USD")
    eur_receiver = factory.account(other_user, "EUR")
    transfers_client.create(user.access_token, usd["id"], usd_receiver["id"], "10000.00")

    response = transfers_client.create(user.access_token, eur["id"], eur_receiver["id"], "10000.00")

    assert response.status_code == 201


@pytest.mark.db
def test_the_limit_starts_again_on_a_new_day(transfers_client, db, factory, user, other_user):
    """After yesterday's 10,000.00, the account can send 10,000.00 again today.

    The test moves the first transfer back one day in the database instead of waiting.
    """
    sender = factory.funded_account(user, "20000.00")
    receiver = factory.account(other_user)
    first = transfers_client.create(user.access_token, sender["id"], receiver["id"], "10000.00")
    db.force_transaction_to_yesterday(first.json()["id"])

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "10000.00")

    assert response.status_code == 201
