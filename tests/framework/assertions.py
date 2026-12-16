"""Shared assertions for API responses."""

from framework.schemas.errors import ErrorResponse


def assert_error(response, status, code):
    """Check an error response in one place: status code, standard format, error code, request id.

    Example: assert_error(response, 409, "EMAIL_TAKEN")
    Returns the error part of the body, if a test wants to check the message too.
    """
    assert response.status_code == status, (
        f"expected status {status}, got {response.status_code}: {response.text}"
    )
    # Raises a ValidationError (and so fails the test) if the body is not the standard format.
    error = ErrorResponse.model_validate(response.json()).error
    assert error.code == code, f"expected error code {code}, got {error.code}"
    assert error.message, "the error message is empty"
    assert str(error.request_id) == response.headers.get("X-Request-ID"), (
        "the request_id in the body is not the X-Request-ID header"
    )
    return error
