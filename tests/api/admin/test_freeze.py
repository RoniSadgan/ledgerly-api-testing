import uuid

import pytest

from framework.assertions import assert_error
from framework.schemas.accounts import Account

pytestmark = pytest.mark.api


def test_freeze_sets_status_frozen(admin_client, accounts_client, factory, admin, user):
    """Freezing returns the account with status frozen, and the owner sees it frozen."""
    account = factory.account(user)

    response = admin_client.freeze(admin.access_token, account["id"])

    assert response.status_code == 200
    assert Account.model_validate(response.json()).status == "frozen"
    owner_view = accounts_client.get_one(user.access_token, account["id"]).json()
    assert owner_view["status"] == "frozen"


def test_freeze_keeps_the_balance(admin_client, factory, admin, user):
    """Freezing an account does not change its balance."""
    account = factory.funded_account(user, "42.00")

    response = admin_client.freeze(admin.access_token, account["id"])

    assert response.json()["balance"] == "42.00"


def test_unfreeze_allows_deposits_again(admin_client, factory, admin, user):
    """After unfreeze, the account is active and accepts deposits again."""
    account = factory.account(user)
    admin_client.freeze(admin.access_token, account["id"])

    response = admin_client.unfreeze(admin.access_token, account["id"])

    assert response.status_code == 200
    assert response.json()["status"] == "active"
    assert admin_client.deposit(admin.access_token, account["id"], "1.00").status_code == 201


def test_freezing_a_frozen_account_returns_200(admin_client, factory, admin, user):
    """Freezing twice is allowed: the second call also returns 200 and the account stays frozen."""
    account = factory.account(user)
    admin_client.freeze(admin.access_token, account["id"])

    response = admin_client.freeze(admin.access_token, account["id"])

    assert response.status_code == 200
    assert response.json()["status"] == "frozen"


@pytest.mark.parametrize("action", ["freeze", "unfreeze"])
def test_freeze_or_unfreeze_unknown_account_returns_404(admin_client, admin, action):
    """Freezing or unfreezing an account that does not exist returns 404."""
    response = getattr(admin_client, action)(admin.access_token, uuid.uuid4())

    assert_error(response, 404, "NOT_FOUND")


@pytest.mark.authz
@pytest.mark.parametrize("action", ["freeze", "unfreeze"])
def test_customer_cannot_freeze_or_unfreeze(admin_client, factory, user, action):
    """A customer calling freeze or unfreeze, even on their own account, gets 403."""
    account = factory.account(user)

    response = getattr(admin_client, action)(user.access_token, account["id"])

    assert_error(response, 403, "FORBIDDEN")
