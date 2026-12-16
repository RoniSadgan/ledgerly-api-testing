"""Helpers for the transaction history tests (GET /accounts/{id}/transactions).

They are fixtures that return a function, so a test can call them many times.
"""

import pytest

from framework.pagination_links import check_page_links
from framework.schemas.accounts import TransactionPage


@pytest.fixture
def read_history(accounts_client):
    """read_history(token, account_id, **params) -> TransactionPage.

    Checks the status (200), the schema and the next/prev/self links of every page it reads.
    """

    def read(token, account_id, **params):
        response = accounts_client.history(token, account_id, **params)
        assert response.status_code == 200, f"history failed: {response.text}"
        check_page_links(response)
        return TransactionPage.model_validate(response.json())

    return read


@pytest.fixture
def deposit(admin_client, admin):
    """deposit(account, "5.00"): the admin deposits into the account; returns the transaction."""

    def make(account, amount):
        response = admin_client.deposit(admin.access_token, account["id"], amount)
        assert response.status_code == 201, f"deposit failed: {response.text}"
        return response.json()

    return make
