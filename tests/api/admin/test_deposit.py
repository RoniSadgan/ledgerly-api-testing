import uuid

import pytest

from framework.assertions import assert_error
from framework.schemas.accounts import Transaction

pytestmark = pytest.mark.api


def test_deposit_returns_201_and_the_transaction(admin_client, factory, admin, user):
    """A deposit returns 201 and a deposit transaction with no sender."""
    account = factory.account(user, "EUR")

    response = admin_client.deposit(admin.access_token, account["id"], "25.00")

    assert response.status_code == 201
    transaction = Transaction.model_validate(response.json())
    assert transaction.type == "deposit"
    assert transaction.from_account_id is None
    assert str(transaction.to_account_id) == account["id"]
    assert transaction.amount == "25.00"
    assert transaction.currency == "EUR"


def test_deposits_add_up_in_the_balance(admin_client, accounts_client, factory, admin, user):
    """Two deposits of 10.25 and 0.75 make the balance 11.00."""
    account = factory.account(user)

    admin_client.deposit(admin.access_token, account["id"], "10.25")
    admin_client.deposit(admin.access_token, account["id"], "0.75")

    balance = accounts_client.get_one(user.access_token, account["id"]).json()["balance"]
    assert balance == "11.00"


@pytest.mark.parametrize(
    "amount, shown_as",
    [("0.01", "0.01"), ("1000000.00", "1000000.00"), ("7", "7.00"), ("7.5", "7.50")],
    ids=["smallest", "largest", "no-decimals", "one-decimal"],
)
def test_deposit_accepts_valid_amounts(admin_client, factory, admin, user, amount, shown_as):
    """The smallest and largest amounts, and amounts with 0 or 1 decimals, are accepted."""
    account = factory.account(user)

    response = admin_client.deposit(admin.access_token, account["id"], amount)

    assert response.status_code == 201
    assert response.json()["amount"] == shown_as


@pytest.mark.parametrize(
    "amount",
    ["0", "0.00", "-5.00", "1000000.01", "10.001", "1e3", "ten", "", "1,000.00", 10.5, 10, None],
    ids=[
        "zero",
        "zero-with-decimals",
        "negative",
        "one-cent-over-max",
        "three-decimals",
        "exponent",
        "words",
        "empty",
        "thousands-comma",
        "json-float",
        "json-integer",
        "null",
    ],
)
def test_deposit_rejects_invalid_amount(
    admin_client, accounts_client, factory, admin, user, amount
):
    """An invalid amount returns 400 VALIDATION_ERROR and the balance does not change."""
    account = factory.account(user)

    response = admin_client.deposit(admin.access_token, account["id"], amount)

    assert_error(response, 400, "VALIDATION_ERROR")
    balance = accounts_client.get_one(user.access_token, account["id"]).json()["balance"]
    assert balance == "0.00"


def test_deposit_to_frozen_account_returns_422(admin_client, accounts_client, factory, admin, user):
    """A deposit to a frozen account returns 422 ACCOUNT_FROZEN and changes nothing."""
    account = factory.funded_account(user, "5.00")
    admin_client.freeze(admin.access_token, account["id"])

    response = admin_client.deposit(admin.access_token, account["id"], "1.00")

    assert_error(response, 422, "ACCOUNT_FROZEN")
    balance = accounts_client.get_one(user.access_token, account["id"]).json()["balance"]
    assert balance == "5.00"


def test_deposit_to_unknown_account_returns_404(admin_client, admin):
    """A deposit to an account id that does not exist returns 404."""
    response = admin_client.deposit(admin.access_token, uuid.uuid4(), "1.00")

    assert_error(response, 404, "NOT_FOUND")


def test_deposit_rejects_unknown_field(admin_client, factory, admin, user):
    """A deposit body with an extra field (here: a currency) returns 400."""
    account = factory.account(user)

    response = admin_client.post(
        f"/admin/accounts/{account['id']}/deposit",
        token=admin.access_token,
        json={"amount": "1.00", "currency": "EUR"},
    )

    assert_error(response, 400, "VALIDATION_ERROR")


@pytest.mark.authz
def test_customer_cannot_deposit(admin_client, factory, user):
    """A customer calling the deposit endpoint, even on their own account, gets 403."""
    account = factory.account(user)

    response = admin_client.deposit(user.access_token, account["id"], "100.00")

    assert_error(response, 403, "FORBIDDEN")
