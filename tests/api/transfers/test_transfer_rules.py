"""POST /transfers: the business rules (404, 422) and the order they are checked in."""

import uuid

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.api


# --- Which accounts ---


def test_unknown_sending_account_returns_404(transfers_client, factory, user, other_user):
    """A from_account_id that does not exist returns 404 NOT_FOUND."""
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, str(uuid.uuid4()), receiver["id"], "1.00")

    assert_error(response, 404, "NOT_FOUND")


def test_unknown_receiving_account_returns_404(transfers_client, accounts_client, factory, user):
    """A to_account_id that does not exist returns 404 and the sender keeps the money."""
    sender = factory.funded_account(user, "10.00")

    response = transfers_client.create(user.access_token, sender["id"], str(uuid.uuid4()), "1.00")

    assert_error(response, 404, "NOT_FOUND")
    assert accounts_client.balance(user.access_token, sender["id"]) == "10.00"


def test_transfer_to_the_same_account_returns_422(transfers_client, accounts_client, factory, user):
    """from and to are the same account: 422 SAME_ACCOUNT, balance unchanged."""
    account = factory.funded_account(user, "10.00")

    response = transfers_client.create(user.access_token, account["id"], account["id"], "1.00")

    assert_error(response, 422, "SAME_ACCOUNT")
    assert accounts_client.balance(user.access_token, account["id"]) == "10.00"


def test_transfer_between_currencies_returns_422(
    transfers_client, accounts_client, factory, user, other_user
):
    """USD to EUR returns 422 CURRENCY_MISMATCH: there is no currency conversion."""
    sender = factory.funded_account(user, "10.00", currency="USD")
    receiver = factory.account(other_user, "EUR")

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    assert_error(response, 422, "CURRENCY_MISMATCH")
    assert accounts_client.balance(user.access_token, sender["id"]) == "10.00"
    assert accounts_client.balance(other_user.access_token, receiver["id"]) == "0.00"


# --- Frozen accounts ---


@pytest.mark.parametrize("frozen_side", ["sender", "receiver"])
def test_transfer_with_a_frozen_account_returns_422(
    transfers_client, accounts_client, admin_client, factory, admin, user, other_user, frozen_side
):
    """If the sender or the receiver is frozen: 422 ACCOUNT_FROZEN, no money moves."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    frozen = sender if frozen_side == "sender" else receiver
    admin_client.freeze(admin.access_token, frozen["id"])

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    assert_error(response, 422, "ACCOUNT_FROZEN")
    assert accounts_client.balance(user.access_token, sender["id"]) == "10.00"
    assert accounts_client.balance(other_user.access_token, receiver["id"]) == "0.00"


def test_transfer_works_again_after_unfreeze(
    transfers_client, admin_client, factory, admin, user, other_user
):
    """After an admin unfreezes the sending account, the same transfer goes through."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    admin_client.freeze(admin.access_token, sender["id"])
    admin_client.unfreeze(admin.access_token, sender["id"])

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    assert response.status_code == 201


# --- Overdraft ---


def test_one_cent_more_than_the_balance_returns_422(
    transfers_client, accounts_client, factory, user, other_user
):
    """Boundary: sending balance + 0.01 returns 422 INSUFFICIENT_FUNDS, nothing moves."""
    sender = factory.funded_account(user, "50.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "50.01")

    assert_error(response, 422, "INSUFFICIENT_FUNDS")
    assert accounts_client.balance(user.access_token, sender["id"]) == "50.00"
    assert accounts_client.balance(other_user.access_token, receiver["id"]) == "0.00"


def test_transfer_from_an_empty_account_returns_422(transfers_client, factory, user, other_user):
    """An account with 0.00 cannot send even the smallest amount."""
    sender = factory.account(user)
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "0.01")

    assert_error(response, 422, "INSUFFICIENT_FUNDS")


def test_balance_is_checked_again_for_each_transfer(transfers_client, factory, user, other_user):
    """60.00 then 50.00 from 100.00: the first works, the second is refused."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)

    first = transfers_client.create(user.access_token, sender["id"], receiver["id"], "60.00")
    second = transfers_client.create(user.access_token, sender["id"], receiver["id"], "50.00")

    assert first.status_code == 201
    assert_error(second, 422, "INSUFFICIENT_FUNDS")


def test_received_money_can_be_sent_on(
    transfers_client, accounts_client, factory, user, other_user
):
    """Money that arrived by transfer can be sent again: the balance is what counts."""
    first = factory.funded_account(user, "20.00")
    middle = factory.account(other_user)
    third = factory.account(factory.user())
    transfers_client.create(user.access_token, first["id"], middle["id"], "20.00")

    response = transfers_client.create(other_user.access_token, middle["id"], third["id"], "20.00")

    assert response.status_code == 201
    assert accounts_client.balance(other_user.access_token, middle["id"]) == "0.00"


# --- The order the rules are checked in (docs/PLAN.md, transfer rules) ---


@pytest.mark.parametrize(
    "amount, description",
    [("0.00", None), ("10.001", None), ("1.00", "d" * 141)],
    ids=["zero-amount", "three-decimals", "description-too-long"],
)
def test_request_format_is_checked_before_same_account(
    transfers_client, factory, user, amount, description
):
    """A malformed request to the same account is 400, not SAME_ACCOUNT (rule 3 before 5)."""
    account = factory.funded_account(user, "10.00")

    response = transfers_client.create(
        user.access_token, account["id"], account["id"], amount, description=description
    )

    assert_error(response, 400, "VALIDATION_ERROR")


def test_amount_is_checked_before_unknown_accounts(transfers_client, user):
    """A bad amount between two accounts that do not exist is 400, not 404 (rule 3 before 4)."""
    response = transfers_client.create(
        user.access_token, str(uuid.uuid4()), str(uuid.uuid4()), "-1.00"
    )

    assert_error(response, 400, "VALIDATION_ERROR")


def test_amount_is_checked_before_the_business_rules(
    transfers_client, admin_client, factory, admin, user, other_user
):
    """Over the max amount, other currency, frozen, empty account: still 400 (rule 3 first)."""
    sender = factory.account(user, "USD")
    receiver = factory.account(other_user, "EUR")
    admin_client.freeze(admin.access_token, sender["id"])

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1000000.01"
    )

    assert_error(response, 400, "VALIDATION_ERROR")


def test_same_account_is_checked_before_the_balance(transfers_client, factory, user):
    """Same account and too little money: the answer is SAME_ACCOUNT (rule 5 before rule 8)."""
    account = factory.funded_account(user, "1.00")

    response = transfers_client.create(user.access_token, account["id"], account["id"], "5.00")

    assert_error(response, 422, "SAME_ACCOUNT")


def test_currency_is_checked_before_frozen(
    transfers_client, admin_client, factory, admin, user, other_user
):
    """Other currency and a frozen sender: the answer is CURRENCY_MISMATCH (rule 6 before 7)."""
    sender = factory.funded_account(user, "10.00", currency="USD")
    receiver = factory.account(other_user, "ILS")
    admin_client.freeze(admin.access_token, sender["id"])

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    assert_error(response, 422, "CURRENCY_MISMATCH")


def test_frozen_is_checked_before_the_balance(
    transfers_client, admin_client, factory, admin, user, other_user
):
    """Frozen sender and too little money: the answer is ACCOUNT_FROZEN (rule 7 before 8)."""
    sender = factory.funded_account(user, "1.00")
    receiver = factory.account(other_user)
    admin_client.freeze(admin.access_token, sender["id"])

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "5.00")

    assert_error(response, 422, "ACCOUNT_FROZEN")
