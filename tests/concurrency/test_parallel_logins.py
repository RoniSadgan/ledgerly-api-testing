"""Many login attempts for one email at the same moment. The rate limiter counts the
attempts under a lock, so exactly 5 go ahead, however fast they arrive.

Without the lock, several attempts could all see "fewer than 5 so far" and all go ahead,
and an attacker could guess many passwords at once instead of 5 per minute.
"""

from concurrent.futures import ThreadPoolExecutor

import pytest

from framework.factories import new_user_data

pytestmark = [pytest.mark.concurrency, pytest.mark.security]


def test_parallel_wrong_logins_let_exactly_five_through(auth_client):
    """20 wrong-password logins at once for one email: exactly 5 get 401, the other 15 get 429."""
    data = new_user_data()
    assert auth_client.register(data).status_code == 201

    with ThreadPoolExecutor(max_workers=20) as pool:
        futures = [
            pool.submit(auth_client.login, data["email"], "Wrong-passw0rd") for _ in range(20)
        ]
        statuses = [future.result().status_code for future in futures]

    assert sorted(statuses) == [401] * 5 + [429] * 15
