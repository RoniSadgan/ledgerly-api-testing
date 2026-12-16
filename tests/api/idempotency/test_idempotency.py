"""POST /transfers with an Idempotency-Key: a retry returns the first transfer and charges
nothing; the same key with a different body is 409. Keys are per user.

Why it matters: a client that gets no answer (timeout, lost connection) does not know if
the transfer happened. It sends the same request again with the same key, and is charged
once either way.

The missing, empty and too long key cases (400) are in transfers/test_create_transfer.py.
"""

import json

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.api


@pytest.fixture
def accounts(factory, user, other_user):
    """A sender with 100.00 and an empty receiver, both USD."""
    return factory.funded_account(user, "100.00"), factory.account(other_user)


# --- A retry with the same key and the same body ---


@pytest.mark.smoke
def test_retry_returns_the_first_transfer(transfers_client, user, accounts):
    """The second request with the same key and body returns 201 and the same transfer."""
    sender, receiver = accounts

    first = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )
    retry = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )

    assert first.status_code == 201
    assert retry.status_code == 201
    assert retry.json() == first.json()


def test_retries_charge_only_once(transfers_client, accounts_client, user, other_user, accounts):
    """Three requests with one key: 10.00 leaves the sender once, and one transfer is listed."""
    sender, receiver = accounts

    for _ in range(3):
        transfers_client.create(
            user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
        )

    assert accounts_client.balance(user.access_token, sender["id"]) == "90.00"
    assert accounts_client.balance(other_user.access_token, receiver["id"]) == "10.00"
    assert transfers_client.list(user.access_token).json()["total"] == 1


def test_spaces_and_key_order_in_the_json_do_not_matter(transfers_client, user, accounts):
    """The same body written with other spaces and key order is a retry, not a new request."""
    sender, receiver = accounts
    first = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )
    same_body = {
        "amount": "10.00",
        "to_account_id": receiver["id"],
        "from_account_id": sender["id"],
    }

    retry = transfers_client.post(
        "/transfers",
        token=user.access_token,
        content=json.dumps(same_body, indent=4),
        headers={"Content-Type": "application/json", "Idempotency-Key": "pay-1"},
    )

    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]


@pytest.mark.parametrize("change", ["spend-the-balance", "freeze-the-sender"])
def test_retry_does_not_check_the_rules_again(
    transfers_client, admin_client, factory, admin, user, other_user, change
):
    """A retry returns the first transfer even if a new one would now be refused (422)."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    first = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )
    if change == "freeze-the-sender":
        admin_client.freeze(admin.access_token, sender["id"])
    # With "spend-the-balance", nothing else is needed: the first transfer left 0.00.

    retry = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )

    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]


# --- The same key with a different body ---


@pytest.mark.parametrize(
    "field, value",
    [
        ("amount", "11.00"),
        ("amount", "10.0"),
        ("description", "Rent"),
        ("to_account_id", "another-receiver"),
    ],
    ids=["other-amount", "same-amount-written-differently", "added-description", "other-receiver"],
)
def test_same_key_with_a_different_body_returns_409(
    transfers_client, accounts_client, factory, user, accounts, field, value
):
    """Same key, one field changed: 409 IDEMPOTENCY_KEY_REUSED and no second charge."""
    sender, receiver = accounts
    body = {"from_account_id": sender["id"], "to_account_id": receiver["id"], "amount": "10.00"}
    transfers_client.create(user.access_token, **body, idempotency_key="pay-1")
    if value == "another-receiver":
        value = factory.account(factory.user())["id"]
    body[field] = value

    response = transfers_client.create(user.access_token, **body, idempotency_key="pay-1")

    assert_error(response, 409, "IDEMPOTENCY_KEY_REUSED")
    assert accounts_client.balance(user.access_token, sender["id"]) == "90.00"


def test_same_key_from_another_sending_account_returns_409(
    transfers_client, accounts_client, factory, user, other_user
):
    """A key is per user, not per account: reusing it from the user's EUR account is 409."""
    usd_sender = factory.funded_account(user, "100.00", currency="USD")
    eur_sender = factory.funded_account(user, "100.00", currency="EUR")
    usd_receiver = factory.account(other_user, "USD")
    eur_receiver = factory.account(other_user, "EUR")
    transfers_client.create(
        user.access_token, usd_sender["id"], usd_receiver["id"], "10.00", idempotency_key="pay-1"
    )

    response = transfers_client.create(
        user.access_token, eur_sender["id"], eur_receiver["id"], "10.00", idempotency_key="pay-1"
    )

    assert_error(response, 409, "IDEMPOTENCY_KEY_REUSED")
    assert accounts_client.balance(user.access_token, eur_sender["id"]) == "100.00"


def test_malformed_retry_returns_400_not_409(transfers_client, user, accounts):
    """The request format is checked before the key: a bad amount with a used key is 400."""
    sender, receiver = accounts
    transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "0.00", idempotency_key="pay-1"
    )

    assert_error(response, 400, "VALIDATION_ERROR")


# --- Which requests share a key ---


def test_keys_are_per_user(transfers_client, factory, user, other_user):
    """Two users can use the same key: each gets their own transfer."""
    third_user = factory.user()
    user_sender = factory.funded_account(user, "10.00")
    other_sender = factory.funded_account(other_user, "10.00")
    receiver = factory.account(third_user)

    first = transfers_client.create(
        user.access_token, user_sender["id"], receiver["id"], "1.00", idempotency_key="pay-1"
    )
    second = transfers_client.create(
        other_user.access_token, other_sender["id"], receiver["id"], "1.00", idempotency_key="pay-1"
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]


@pytest.mark.parametrize(
    "second_key", ["pay-2", "PAY-1"], ids=["other-key", "same-key-other-letter-case"]
)
def test_a_different_key_makes_a_new_transfer(
    transfers_client, accounts_client, user, accounts, second_key
):
    """The same body with another key (letter case counts) is a second transfer."""
    sender, receiver = accounts

    first = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )
    second = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key=second_key
    )

    assert second.status_code == 201
    assert second.json()["id"] != first.json()["id"]
    assert accounts_client.balance(user.access_token, sender["id"]) == "80.00"


def test_refused_transfer_does_not_use_up_the_key(
    transfers_client, admin_client, admin, factory, user, other_user
):
    """A transfer refused for low balance can be sent again with the same key after a deposit."""
    sender = factory.funded_account(user, "5.00")
    receiver = factory.account(other_user)
    refused = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )
    admin_client.deposit(admin.access_token, sender["id"], "5.00")

    retry = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "10.00", idempotency_key="pay-1"
    )

    assert_error(refused, 422, "INSUFFICIENT_FUNDS")
    assert retry.status_code == 201
