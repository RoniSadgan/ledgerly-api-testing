"""User enumeration: can an attacker find out which emails are registered?"""

import uuid

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.security


def test_login_gives_same_error_for_unknown_email_and_wrong_password(auth_client, user):
    """Login answers an unknown email and a wrong password with the same status, code and message.

    (Register does say "email taken"; that is a known, accepted trade-off. See DECISIONS.md.)
    """
    wrong_password = auth_client.login(user.email, "Wrong-passw0rd")
    unknown_email = auth_client.login(f"nobody-{uuid.uuid4().hex}@example.com", "Wrong-passw0rd")

    first = assert_error(wrong_password, 401, "UNAUTHORIZED")
    second = assert_error(unknown_email, 401, "UNAUTHORIZED")
    assert first.message == second.message
