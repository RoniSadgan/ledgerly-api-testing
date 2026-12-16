"""The 500 handler in app/errors.py.

The black-box tests cannot reach it on purpose: every 500 they found was fixed. So this
unit test calls the handler directly, with an error whose text holds SQL and a file path,
and checks that none of it reaches the client.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.errors import handle_unexpected_error

pytestmark = pytest.mark.unit


def test_unexpected_error_sends_a_generic_message_only():
    """A 500 body has only the standard code, a generic message and the request id."""
    # The handler only reads request.state.request_id, so a simple stand-in is enough.
    request = SimpleNamespace(state=SimpleNamespace(request_id="request-1"))
    error = RuntimeError('SELECT password_hash FROM users; File "/srv/app/routes/auth.py"')

    response = asyncio.run(handle_unexpected_error(request, error))

    assert response.status_code == 500
    assert json.loads(response.body) == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "Something went wrong on our side.",
            "request_id": "request-1",
        }
    }
    assert response.headers["X-Request-ID"] == "request-1"
