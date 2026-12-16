"""Response time: the two busiest calls answer in under 1 second, on an account with 100 rows.

This is a simple time limit on one request, not a load test. It catches a slow query (for
example, a missing index or reading the whole history to show one page) before users do.
The limit is wide on purpose, so a slow CI machine does not make the tests flaky.
"""

import pytest

pytestmark = pytest.mark.api

MAX_SECONDS = 1.0
ROWS = 100


@pytest.fixture(scope="module")
def busy_account(factory, admin_client, admin):
    """A customer and a USD account with 100 transactions (one funding deposit and 99 more)."""
    customer = factory.user()
    account = factory.funded_account(customer, "1000.00")
    for _ in range(ROWS - 1):
        response = admin_client.deposit(admin.access_token, account["id"], "1.00")
        assert response.status_code == 201, f"deposit failed: {response.text}"
    return customer, account


def test_history_with_100_rows_answers_in_under_1_second(accounts_client, busy_account):
    """GET /accounts/{id}/transactions with page_size=100 returns 100 rows in under 1 second."""
    customer, account = busy_account

    response = accounts_client.history(customer.access_token, account["id"], page_size=ROWS)

    assert response.status_code == 200, response.text
    assert len(response.json()["items"]) == ROWS
    seconds = response.elapsed.total_seconds()
    assert seconds < MAX_SECONDS, f"history took {seconds:.3f} s"


def test_transfer_from_account_with_100_rows_answers_in_under_1_second(
    transfers_client, factory, busy_account, other_user
):
    """POST /transfers from an account with 100 transactions answers 201 in under 1 second."""
    customer, account = busy_account
    receiver = factory.account(other_user)

    response = transfers_client.create(customer.access_token, account["id"], receiver["id"], "1.00")

    assert response.status_code == 201, response.text
    seconds = response.elapsed.total_seconds()
    assert seconds < MAX_SECONDS, f"transfer took {seconds:.3f} s"
