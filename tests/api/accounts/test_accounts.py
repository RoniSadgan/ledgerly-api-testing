import uuid

import pytest

from framework.assertions import assert_error
from framework.schemas.accounts import Account

pytestmark = pytest.mark.api


# --- Create ---


@pytest.mark.parametrize("currency", ["USD", "EUR", "ILS"])
def test_create_account_in_each_currency(accounts_client, user, currency):
    """A customer can open an account in each supported currency; it starts active at 0.00."""
    response = accounts_client.create(user.access_token, currency)

    assert response.status_code == 201
    account = Account.model_validate(response.json())
    assert account.currency == currency
    assert account.balance == "0.00"
    assert account.status == "active"
    assert str(account.user_id) == user.id


def test_customer_can_have_all_three_currencies(accounts_client, factory, user):
    """One customer can hold a USD, an EUR and an ILS account at the same time."""
    for currency in ["USD", "EUR", "ILS"]:
        factory.account(user, currency)

    accounts = accounts_client.list(user.access_token).json()

    assert sorted(account["currency"] for account in accounts) == ["EUR", "ILS", "USD"]


def test_second_account_in_same_currency_returns_409(accounts_client, factory, user):
    """A customer cannot open a second account in a currency they already have."""
    factory.account(user, "USD")

    response = accounts_client.create(user.access_token, "USD")

    assert_error(response, 409, "ACCOUNT_EXISTS")


def test_two_customers_can_each_have_a_usd_account(factory, user, other_user):
    """One account per currency is per customer, not one per currency for the whole bank."""
    first = factory.account(user, "USD")
    second = factory.account(other_user, "USD")

    assert first["id"] != second["id"]


@pytest.mark.parametrize(
    "currency",
    ["GBP", "usd", "US", "", None, 840],
    ids=["unsupported", "lowercase", "too-short", "empty", "null", "number"],
)
def test_create_account_rejects_invalid_currency(accounts_client, user, currency):
    """A currency that is not exactly USD, EUR or ILS returns 400."""
    response = accounts_client.create(user.access_token, currency)

    assert_error(response, 400, "VALIDATION_ERROR")


def test_create_account_rejects_missing_currency(accounts_client, user):
    """A create request without currency returns 400."""
    response = accounts_client.post("/accounts", token=user.access_token, json={})

    assert_error(response, 400, "VALIDATION_ERROR")


def test_create_account_without_token_returns_401(accounts_client):
    """Opening an account needs a logged-in customer."""
    response = accounts_client.post("/accounts", json={"currency": "USD"})

    assert_error(response, 401, "UNAUTHORIZED")


# --- List and get ---


def test_new_customer_has_no_accounts(accounts_client, user):
    """GET /accounts for a new customer returns an empty list."""
    response = accounts_client.list(user.access_token)

    assert response.status_code == 200
    assert response.json() == []


def test_list_accounts_returns_own_accounts(accounts_client, factory, user):
    """GET /accounts returns the customer's accounts with the right fields."""
    created = factory.account(user, "EUR")

    response = accounts_client.list(user.access_token)

    assert response.status_code == 200
    accounts = [Account.model_validate(item) for item in response.json()]
    assert [str(account.id) for account in accounts] == [created["id"]]


def test_get_own_account(accounts_client, factory, user):
    """GET /accounts/{id} returns the owner's account."""
    created = factory.account(user, "ILS")

    response = accounts_client.get_one(user.access_token, created["id"])

    assert response.status_code == 200
    assert Account.model_validate(response.json()).model_dump(mode="json") == created


def test_get_unknown_account_returns_404(accounts_client, user):
    """An account id that does not exist returns 404 NOT_FOUND."""
    response = accounts_client.get_one(user.access_token, uuid.uuid4())

    assert_error(response, 404, "NOT_FOUND")


def test_get_account_with_invalid_id_returns_400(accounts_client, user):
    """An account id that is not a UUID returns 400, not 404 or 500."""
    response = accounts_client.get_one(user.access_token, "not-a-uuid")

    assert_error(response, 400, "VALIDATION_ERROR")


def test_balance_shows_deposits_with_two_decimals(factory, user):
    """After a deposit of 10.5, the balance is shown as "10.50"."""
    account = factory.funded_account(user, "10.5")

    assert account["balance"] == "10.50"
