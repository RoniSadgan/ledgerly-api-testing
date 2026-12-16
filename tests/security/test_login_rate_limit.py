"""Login rate limit: at most 5 login attempts per minute for one email; the 6th gets
429 RATE_LIMITED with a Retry-After header. This slows down password guessing.

Each test registers its own user without logging in, so no attempt is used up before
the test starts. (The `user` fixture logs in once, which would count as an attempt.)
"""

import uuid

import pytest

from framework.assertions import assert_error
from framework.factories import new_user_data

pytestmark = pytest.mark.security

WRONG_PASSWORD = "Wrong-passw0rd"


@pytest.fixture
def registered(auth_client):
    """A new customer that has not logged in yet: the register body (email, password, ...)."""
    data = new_user_data()
    response = auth_client.register(data)
    assert response.status_code == 201, f"register failed: {response.text}"
    return data


def use_up_attempts(auth_client, email, password=WRONG_PASSWORD):
    """Send 5 logins for the email, and check none of them was refused by the limit."""
    for _ in range(5):
        response = auth_client.login(email, password)
        assert response.status_code != 429, "refused before the 6th attempt"


def test_sixth_attempt_in_a_minute_returns_429_with_retry_after(auth_client, registered):
    """5 wrong passwords get 401; the 6th attempt gets 429 and a Retry-After of 1-60 seconds."""
    for _ in range(5):
        assert_error(auth_client.login(registered["email"], WRONG_PASSWORD), 401, "UNAUTHORIZED")

    response = auth_client.login(registered["email"], WRONG_PASSWORD)

    assert_error(response, 429, "RATE_LIMITED")
    assert 1 <= int(response.headers["Retry-After"]) <= 60


def test_right_password_is_refused_while_limited(auth_client, registered):
    """After 5 wrong passwords, the right password also gets 429 and no tokens.

    Otherwise an attacker could keep guessing: a 200 among the 429s would show the password.
    """
    use_up_attempts(auth_client, registered["email"])

    response = auth_client.login(registered["email"], registered["password"])

    assert_error(response, 429, "RATE_LIMITED")
    assert "access_token" not in response.text


def test_successful_logins_count_too(auth_client, registered):
    """The limit counts every attempt: after 5 successful logins, the 6th gets 429."""
    use_up_attempts(auth_client, registered["email"], registered["password"])

    response = auth_client.login(registered["email"], registered["password"])

    assert_error(response, 429, "RATE_LIMITED")


def test_limit_is_per_email(auth_client, registered, user):
    """One email at its limit does not block another user's login."""
    use_up_attempts(auth_client, registered["email"])

    response = auth_client.login(user.email, user.password)

    assert response.status_code == 200


def test_letter_case_does_not_reset_the_limit(auth_client, registered):
    """5 attempts with the email in small letters, then one in capitals: still 429.

    Login ignores the email's letter case, so the limit must too, or it is easy to get around.
    """
    use_up_attempts(auth_client, registered["email"])

    response = auth_client.login(registered["email"].upper(), registered["password"])

    assert_error(response, 429, "RATE_LIMITED")


def test_unknown_email_is_limited_the_same_way(auth_client):
    """An email that was never registered also gets 429 on the 6th attempt.

    If only registered emails were limited, the 429 would tell an attacker which emails exist.
    """
    email = f"nobody-{uuid.uuid4().hex}@example.com"
    use_up_attempts(auth_client, email)

    response = auth_client.login(email, WRONG_PASSWORD)

    assert_error(response, 429, "RATE_LIMITED")


def test_bad_login_body_is_400_and_not_counted(auth_client, registered):
    """A login without a password is a malformed request (400). It does not use up an attempt."""
    for _ in range(6):
        bad = auth_client.post("/auth/login", json={"email": registered["email"]})
        assert_error(bad, 400, "VALIDATION_ERROR")

    response = auth_client.login(registered["email"], registered["password"])

    assert response.status_code == 200
