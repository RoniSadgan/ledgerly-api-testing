"""Many webhooks created at the same moment. The API locks the user's row, so the
"at most 5" check and the insert run for one request at a time.

Without the lock, several requests could all count 4 webhooks and all add one.
"""

from concurrent.futures import ThreadPoolExecutor

import pytest

pytestmark = pytest.mark.concurrency


def test_parallel_creates_never_go_over_the_limit(webhooks_client, db, user):
    """20 webhooks created at once: exactly 5 are saved, the other 15 get 422."""
    urls = [f"https://example.com/hook/{number}" for number in range(20)]

    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        futures = [pool.submit(webhooks_client.create, user.access_token, url) for url in urls]
        statuses = [future.result().status_code for future in futures]

    assert sorted(statuses) == [201] * 5 + [422] * 15
    assert len(db.get_webhooks(user.id)) == 5
