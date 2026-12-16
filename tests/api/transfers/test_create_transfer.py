"""POST /transfers: transfers that work, and requests that are malformed (400)."""

import pytest

from framework.assertions import assert_error
from framework.schemas.accounts import Transaction

pytestmark = pytest.mark.api


# --- Transfers that work ---


@pytest.mark.smoke
def test_transfer_returns_201_and_the_transfer(transfers_client, factory, user, other_user):
    """A valid transfer returns 201 and the transfer: type, both accounts, amount, currency."""
    sender = factory.funded_account(user, "100.00", currency="EUR")
    receiver = factory.account(other_user, "EUR")

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "30.00", description="Rent"
    )

    assert response.status_code == 201
    transfer = Transaction.model_validate(response.json())
    assert transfer.type == "transfer"
    assert str(transfer.from_account_id) == sender["id"]
    assert str(transfer.to_account_id) == receiver["id"]
    assert transfer.amount == "30.00"
    assert transfer.currency == "EUR"
    assert transfer.description == "Rent"


def test_transfer_moves_money_between_the_accounts(
    transfers_client, accounts_client, factory, user, other_user
):
    """After sending 30.25 from 100.00, the sender has 69.75 and the receiver 30.25."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)

    transfers_client.create(user.access_token, sender["id"], receiver["id"], "30.25")

    assert accounts_client.balance(user.access_token, sender["id"]) == "69.75"
    assert accounts_client.balance(other_user.access_token, receiver["id"]) == "30.25"


def test_transfer_of_the_whole_balance_leaves_zero(
    transfers_client, accounts_client, factory, user, other_user
):
    """Boundary: sending exactly the balance is allowed and leaves 0.00."""
    sender = factory.funded_account(user, "45.67")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "45.67")

    assert response.status_code == 201
    assert accounts_client.balance(user.access_token, sender["id"]) == "0.00"


def test_smallest_amount_is_accepted(transfers_client, factory, user, other_user):
    """Boundary: 0.01 is the smallest amount that can be sent."""
    sender = factory.funded_account(user, "1.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "0.01")

    assert response.status_code == 201
    assert response.json()["amount"] == "0.01"


def test_amount_without_decimals_is_shown_with_two(transfers_client, factory, user, other_user):
    """An amount of "7" is accepted and returned as "7.00"."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "7")

    assert response.status_code == 201
    assert response.json()["amount"] == "7.00"


def test_description_is_optional(transfers_client, factory, user, other_user):
    """A transfer with no description is accepted and returns description null."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    assert response.status_code == 201
    assert response.json()["description"] is None


def test_description_of_140_characters_is_accepted(transfers_client, factory, user, other_user):
    """Boundary: a description of exactly 140 characters is accepted and returned unchanged."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    description = "d" * 140

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", description=description
    )

    assert response.status_code == 201
    assert response.json()["description"] == description


def test_customer_can_send_to_another_customers_account_they_cannot_see(
    transfers_client, accounts_client, factory, user, other_user
):
    """The receiver's account belongs to someone else; the sender only needs its id."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    assert accounts_client.get_one(user.access_token, receiver["id"]).status_code == 404

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    assert response.status_code == 201


# --- Malformed requests: 400, and no money moves ---


@pytest.mark.parametrize(
    "amount",
    ["0", "0.00", "-5.00", "10.001", "1000000.01", 10.5, "ten"],
    ids=[
        "zero",
        "zero-with-decimals",
        "negative",
        "three-decimals",
        "one-cent-over-max",
        "json-float",
        "words",
    ],
)
def test_transfer_rejects_invalid_amount(
    transfers_client, accounts_client, factory, user, other_user, amount
):
    """An invalid amount returns 400 VALIDATION_ERROR and neither balance changes."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(user.access_token, sender["id"], receiver["id"], amount)

    assert_error(response, 400, "VALIDATION_ERROR")
    assert accounts_client.balance(user.access_token, sender["id"]) == "100.00"
    assert accounts_client.balance(other_user.access_token, receiver["id"]) == "0.00"


@pytest.mark.parametrize("missing", ["from_account_id", "to_account_id", "amount"])
def test_transfer_rejects_missing_field(transfers_client, factory, user, other_user, missing):
    """A transfer body without from_account_id, to_account_id or amount returns 400."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    body = {"from_account_id": sender["id"], "to_account_id": receiver["id"], "amount": "1.00"}
    del body[missing]

    response = transfers_client.post(
        "/transfers", token=user.access_token, json=body, headers={"Idempotency-Key": "k"}
    )

    assert_error(response, 400, "VALIDATION_ERROR")


def test_transfer_rejects_account_id_that_is_not_a_uuid(transfers_client, factory, user):
    """A to_account_id that is not a UUID returns 400, not 404 or 500."""
    sender = factory.funded_account(user, "10.00")

    response = transfers_client.create(user.access_token, sender["id"], "12345", "1.00")

    assert_error(response, 400, "VALIDATION_ERROR")


def test_description_of_141_characters_is_rejected(transfers_client, factory, user, other_user):
    """Boundary: a description of 141 characters returns 400."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", description="d" * 141
    )

    assert_error(response, 400, "VALIDATION_ERROR")


# --- The Idempotency-Key header ---


def test_transfer_without_idempotency_key_is_rejected(
    transfers_client, accounts_client, factory, user, other_user
):
    """A transfer with no Idempotency-Key header returns 400 and moves no money."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    body = {"from_account_id": sender["id"], "to_account_id": receiver["id"], "amount": "1.00"}

    response = transfers_client.post("/transfers", token=user.access_token, json=body)

    assert_error(response, 400, "VALIDATION_ERROR")
    assert accounts_client.balance(user.access_token, sender["id"]) == "10.00"


def test_idempotency_key_of_64_characters_is_accepted(transfers_client, factory, user, other_user):
    """Boundary: an Idempotency-Key of 64 characters (the maximum) is accepted."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", idempotency_key="k" * 64
    )

    assert response.status_code == 201


@pytest.mark.parametrize("key", ["", "k" * 65], ids=["empty", "65-characters"])
def test_idempotency_key_that_is_empty_or_too_long_is_rejected(
    transfers_client, factory, user, other_user, key
):
    """Boundary: an empty Idempotency-Key, or one of 65 characters, returns 400."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", idempotency_key=key
    )

    assert_error(response, 400, "VALIDATION_ERROR")
