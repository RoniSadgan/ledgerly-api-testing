"""Self-tests for assert_error: it must pass on a correct error and fail on every kind of wrong one.

These use fake responses, so they need no API. If assert_error had a bug, every test
that uses it could pass when the API is wrong.
"""

import httpx
import pydantic
import pytest

from framework.assertions import assert_error

REQUEST_ID = "6f1c2b4e-1111-4222-8333-944455556666"


def fake_response(status=409, code="EMAIL_TAKEN", request_id=REQUEST_ID, header=REQUEST_ID):
    body = {"error": {"code": code, "message": "Some message.", "request_id": request_id}}
    return httpx.Response(status, json=body, headers={"X-Request-ID": header})


def test_passes_on_a_correct_error():
    """assert_error passes and returns the error when status, code and format are right."""
    error = assert_error(fake_response(), 409, "EMAIL_TAKEN")

    assert error.message == "Some message."


# The parameter is the one thing that is wrong, not the response itself: Allure tells test
# cases apart by their parameters, and every response would print as <Response [409 ...]>.
@pytest.mark.parametrize(
    "wrong_part",
    [{"status": 400}, {"code": "VALIDATION_ERROR"}, {"header": "a-different-id"}],
    ids=["wrong-status", "wrong-code", "request-id-not-header"],
)
def test_fails_on_wrong_status_code_or_request_id(wrong_part):
    """assert_error fails when the status, the code or the request id is wrong."""
    with pytest.raises(AssertionError):
        assert_error(fake_response(**wrong_part), 409, "EMAIL_TAKEN")


@pytest.mark.parametrize(
    "body",
    [
        {"detail": "Not found"},
        {"error": {"code": "EMAIL_TAKEN", "message": "x", "request_id": REQUEST_ID, "trace": "x"}},
        {"error": {"code": "EMAIL_TAKEN", "message": "x", "request_id": "not-a-uuid"}},
    ],
    ids=["not-standard-format", "extra-field", "request-id-not-uuid"],
)
def test_fails_when_body_is_not_the_standard_format(body):
    """assert_error fails when the body is not exactly the standard error format."""
    response = httpx.Response(409, json=body, headers={"X-Request-ID": REQUEST_ID})

    with pytest.raises(pydantic.ValidationError):
        assert_error(response, 409, "EMAIL_TAKEN")
