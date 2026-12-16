"""POST /webhooks: saving a webhook URL, the URL rules through the real endpoint, and the
limit of 5 webhooks per user.

Every URL trick is unit tested in api/tests/unit/test_url_validator.py. Here, one URL per
rule shows that the endpoint really uses the validator and answers in the standard format.
"""

import pytest

from framework.assertions import assert_error
from framework.schemas.webhooks import Webhook

pytestmark = pytest.mark.api


def test_create_webhook_returns_201_and_the_url_exactly_as_sent(webhooks_client, user):
    """A valid https URL is saved (201); the answer matches the schema and has the URL unchanged."""
    url = "https://Hooks.Example.com/ledgerly?token=abc&x=1"

    response = webhooks_client.create(user.access_token, url)

    assert response.status_code == 201, response.text
    webhook = Webhook.model_validate(response.json())
    assert webhook.url == url


def test_created_webhook_is_in_the_list(webhooks_client, user):
    """A new webhook shows up in GET /webhooks with the same id and URL."""
    created = webhooks_client.create(user.access_token, "https://example.com/hook").json()

    listed = webhooks_client.list(user.access_token).json()

    assert listed == [created]


@pytest.mark.parametrize(
    "url, reason",
    [
        ("http://example.com/hook", "scheme must be https"),
        ("https://example.com/" + "a" * 2029, "at most 2048 characters"),
        ("https://example.com/a b", "spaces"),
        ("https://user:pass@example.com/", "username or password"),
        ("https://example.com:8080/", "port must be 443"),
        ("https://LOCALHOST./", "is not allowed"),
        ("https://metadata.google.internal/", "is not allowed"),
        ("https://169.254.169.254/latest/meta-data/", "blocked range 169.254.0.0/16"),
        ("https://172.20.0.1/", "blocked range 172.16.0.0/12"),
        ("https://[::1]/", "blocked range ::1/128"),
        ("https://[::ffff:10.0.0.1]/", "blocked range 10.0.0.0/8"),
        ("https://2130706433/", "four numbers"),
    ],
    ids=[
        "http",
        "2049-chars",
        "space",
        "credentials",
        "port-8080",
        "localhost-upper-case-dot",
        "gcp-metadata",
        "aws-metadata-ip",
        "private-172.20",
        "ipv6-loopback",
        "ipv4-mapped-ipv6",
        "decimal-ip",
    ],
)
def test_unsafe_url_is_rejected_and_not_saved(webhooks_client, user, url, reason):
    """Each URL rule gives 422 INVALID_WEBHOOK_URL with the reason, and nothing is saved."""
    response = webhooks_client.create(user.access_token, url)

    error = assert_error(response, 422, "INVALID_WEBHOOK_URL")
    assert reason in error.message
    assert webhooks_client.list(user.access_token).json() == []


@pytest.mark.parametrize(
    "body",
    [{}, {"url": None}, {"url": 123}, {"url": ["https://example.com"]}],
    ids=["missing-url", "null", "number", "list"],
)
def test_malformed_body_returns_400(webhooks_client, user, body):
    """A missing url, or a url that is not a string, is a malformed request: 400, not 422."""
    response = webhooks_client.post("/webhooks", token=user.access_token, json=body)

    assert_error(response, 400, "VALIDATION_ERROR")


def test_the_same_url_can_be_saved_twice(webhooks_client, user):
    """Saving the same URL again makes a second webhook with a new id (duplicates are allowed)."""
    first = webhooks_client.create(user.access_token, "https://example.com/hook")
    second = webhooks_client.create(user.access_token, "https://example.com/hook")

    assert second.status_code == 201
    assert second.json()["id"] != first.json()["id"]


def create_many(webhooks_client, user, count):
    for number in range(count):
        response = webhooks_client.create(user.access_token, f"https://example.com/hook/{number}")
        assert response.status_code == 201, response.text


def test_sixth_webhook_is_rejected(webhooks_client, user):
    """5 webhooks are allowed; the 6th gives 422 WEBHOOK_LIMIT_REACHED and is not saved."""
    create_many(webhooks_client, user, 5)

    response = webhooks_client.create(user.access_token, "https://example.com/hook/6")

    assert_error(response, 422, "WEBHOOK_LIMIT_REACHED")
    assert len(webhooks_client.list(user.access_token).json()) == 5


def test_limit_is_per_user(webhooks_client, user, other_user):
    """A user at the limit does not stop another user from adding a webhook."""
    create_many(webhooks_client, user, 5)

    response = webhooks_client.create(other_user.access_token, "https://example.com/hook")

    assert response.status_code == 201


def test_deleting_a_webhook_frees_a_place_under_the_limit(webhooks_client, user):
    """At the limit, deleting one webhook lets the user add one again."""
    create_many(webhooks_client, user, 5)
    first_id = webhooks_client.list(user.access_token).json()[0]["id"]
    webhooks_client.delete_one(user.access_token, first_id)

    response = webhooks_client.create(user.access_token, "https://example.com/hook/new")

    assert response.status_code == 201
