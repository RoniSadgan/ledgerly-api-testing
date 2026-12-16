import uuid

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.api


def test_unknown_url_returns_standard_404(client):
    """An unknown URL returns 404 NOT_FOUND in the standard error format."""
    response = client.get("/this-url-does-not-exist")

    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert error["code"] == "NOT_FOUND"
    assert error["message"]
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_wrong_method_returns_standard_405(client):
    """A method the URL does not support returns 405 METHOD_NOT_ALLOWED with an Allow header."""
    response = client.post("/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert response.headers["Allow"] == "GET"


def test_body_that_is_not_utf8_returns_validation_error(client):
    """A JSON body with bytes that are not UTF-8 returns 400 VALIDATION_ERROR, like any bad body."""
    response = client.post(
        "/auth/login",
        content=b'{"email": "\xff\xfe"}',
        headers={"Content-Type": "application/json"},
    )

    assert_error(response, 400, "VALIDATION_ERROR")


def test_each_response_gets_a_new_request_id(client):
    """Every response has an X-Request-ID that is a UUID and differs between requests."""
    first = client.get("/health").headers["X-Request-ID"]
    second = client.get("/health").headers["X-Request-ID"]

    uuid.UUID(first)  # raises ValueError if it is not a UUID
    uuid.UUID(second)
    assert first != second
