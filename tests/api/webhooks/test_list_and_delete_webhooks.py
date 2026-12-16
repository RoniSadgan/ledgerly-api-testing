"""GET /webhooks and DELETE /webhooks/{id} for the owner. Other users and roles are in
tests/authz/test_webhook_access.py."""

import uuid

import pytest

from framework.assertions import assert_error
from framework.schemas.webhooks import Webhook

pytestmark = pytest.mark.api


def test_new_user_has_no_webhooks(webhooks_client, user):
    """A new user's webhook list is an empty list (200), not an error."""
    response = webhooks_client.list(user.access_token)

    assert response.status_code == 200
    assert response.json() == []


def test_list_is_oldest_first_and_matches_the_schema(webhooks_client, user):
    """The list has every webhook of the user, oldest first, each matching the schema."""
    urls = ["https://example.com/1", "https://example.com/2", "https://example.com/3"]
    for url in urls:
        webhooks_client.create(user.access_token, url)

    listed = [
        Webhook.model_validate(item) for item in webhooks_client.list(user.access_token).json()
    ]

    assert [webhook.url for webhook in listed] == urls


def test_delete_returns_204_and_the_webhook_is_gone(webhooks_client, user):
    """Deleting a webhook returns 204 with an empty body, and it is no longer listed."""
    keep = webhooks_client.create(user.access_token, "https://example.com/keep").json()
    remove = webhooks_client.create(user.access_token, "https://example.com/remove").json()

    response = webhooks_client.delete_one(user.access_token, remove["id"])

    assert response.status_code == 204
    assert response.content == b""
    assert webhooks_client.list(user.access_token).json() == [keep]


def test_deleting_twice_returns_404(webhooks_client, user):
    """A webhook that was already deleted is not found the second time."""
    webhook = webhooks_client.create(user.access_token, "https://example.com/hook").json()
    webhooks_client.delete_one(user.access_token, webhook["id"])

    response = webhooks_client.delete_one(user.access_token, webhook["id"])

    assert_error(response, 404, "NOT_FOUND")


def test_delete_unknown_id_returns_404(webhooks_client, user):
    """A webhook id that does not exist returns 404."""
    response = webhooks_client.delete_one(user.access_token, uuid.uuid4())

    assert_error(response, 404, "NOT_FOUND")


def test_delete_with_an_id_that_is_not_a_uuid_returns_400(webhooks_client, user):
    """An id that is not a UUID is a malformed request (400), not 404 and not 500."""
    response = webhooks_client.delete_one(user.access_token, "not-a-uuid")

    assert_error(response, 400, "VALIDATION_ERROR")
