"""The login rate limiter. Each test passes its own clock times (now=...), so a test
about "one minute later" does not have to wait a minute.

Each test uses its own email, because the limiter keeps its counts for the whole test run.
"""

import uuid

import pytest

from app.rate_limit import count_login_attempt

pytestmark = pytest.mark.unit


def new_email():
    return f"user-{uuid.uuid4().hex}@example.com"


def test_five_attempts_go_ahead_and_the_sixth_is_refused():
    """Attempts 1 to 5 in one minute return 0 (go ahead); the 6th returns seconds to wait."""
    email = new_email()

    results = [count_login_attempt(email, now=1000 + second) for second in range(6)]

    assert results[:5] == [0, 0, 0, 0, 0]
    assert results[5] > 0


def test_wait_time_is_until_the_oldest_attempt_is_a_minute_old():
    """5 attempts at t=0 to t=4. At t=10 the wait is 50 seconds: the one at t=0 ends at t=60."""
    email = new_email()
    for second in range(5):
        count_login_attempt(email, now=second)

    assert count_login_attempt(email, now=10) == 50


def test_wait_time_is_rounded_up_to_a_whole_second():
    """0.5 seconds left gives Retry-After 1, not 0: a client that waits that long is let in."""
    email = new_email()
    for _ in range(5):
        count_login_attempt(email, now=0)

    assert count_login_attempt(email, now=59.5) == 1


def test_attempts_older_than_a_minute_no_longer_count():
    """Boundary: 5 attempts at t=0 block until t=60. At exactly t=60 an attempt goes ahead."""
    email = new_email()
    for _ in range(5):
        count_login_attempt(email, now=0)

    assert count_login_attempt(email, now=59.9) > 0
    assert count_login_attempt(email, now=60) == 0


def test_refused_attempts_do_not_make_the_wait_longer():
    """Attempts refused at t=30 and t=50 are not counted, so the email is free again at t=60."""
    email = new_email()
    for _ in range(5):
        count_login_attempt(email, now=0)
    count_login_attempt(email, now=30)
    count_login_attempt(email, now=50)

    assert count_login_attempt(email, now=60) == 0


def test_each_email_has_its_own_count():
    """One email at its limit does not block another email."""
    blocked = new_email()
    for _ in range(5):
        count_login_attempt(blocked, now=0)

    assert count_login_attempt(blocked, now=1) > 0
    assert count_login_attempt(new_email(), now=1) == 0
