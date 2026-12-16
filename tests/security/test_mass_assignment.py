"""Mass assignment: sending fields the client must not control, hoping the API saves them."""

import uuid

import pytest

from framework.assertions import assert_error
from framework.factories import new_user_data

pytestmark = pytest.mark.security


@pytest.mark.parametrize(
    "extra_field",
    [{"role": "admin"}, {"id": "00000000-0000-0000-0000-000000000001"}, {"password_hash": "x"}],
    ids=["role", "id", "password_hash"],
)
def test_register_rejects_fields_the_client_must_not_set(auth_client, db, extra_field):
    """Register with role, id or password_hash returns 400, and no user is created."""
    data = new_user_data()

    response = auth_client.register({**data, **extra_field})

    assert_error(response, 400, "VALIDATION_ERROR")
    assert db.get_user_by_email(data["email"]) is None


@pytest.mark.parametrize(
    "extra_field",
    [{"balance": "1000000.00"}, {"status": "frozen"}, {"user_id": str(uuid.uuid4())}],
    ids=["balance", "status", "user_id"],
)
def test_create_account_rejects_fields_the_client_must_not_set(accounts_client, user, extra_field):
    """Opening an account with a balance, status or owner in the body returns 400."""
    response = accounts_client.post(
        "/accounts", token=user.access_token, json={"currency": "USD", **extra_field}
    )

    assert_error(response, 400, "VALIDATION_ERROR")
    assert accounts_client.list(user.access_token).json() == []


@pytest.mark.parametrize(
    "extra_field",
    [{"currency": "EUR"}, {"type": "deposit"}, {"created_by": str(uuid.uuid4())}],
    ids=["currency", "type", "created_by"],
)
def test_transfer_rejects_fields_the_client_must_not_set(
    transfers_client, accounts_client, factory, user, other_user, extra_field
):
    """A transfer with a currency, type or author in the body returns 400 and moves nothing."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    body = {"from_account_id": sender["id"], "to_account_id": receiver["id"], "amount": "1.00"}

    response = transfers_client.post(
        "/transfers",
        token=user.access_token,
        json={**body, **extra_field},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )

    assert_error(response, 400, "VALIDATION_ERROR")
    assert accounts_client.balance(user.access_token, sender["id"]) == "10.00"


@pytest.mark.parametrize(
    "extra_field",
    [{"user_id": str(uuid.uuid4())}, {"id": str(uuid.uuid4())}, {"created_at": "2020-01-01"}],
    ids=["user_id", "id", "created_at"],
)
def test_webhook_rejects_fields_the_client_must_not_set(webhooks_client, db, user, extra_field):
    """A webhook with an owner, id or creation time in the body returns 400 and saves nothing."""
    response = webhooks_client.post(
        "/webhooks",
        token=user.access_token,
        json={"url": "https://example.com/hook", **extra_field},
    )

    assert_error(response, 400, "VALIDATION_ERROR")
    assert db.get_webhooks(user.id) == []
